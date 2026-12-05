"""Compatibility & security tests for Vercel deployment, PostgreSQL adapter, and production guardrails."""

import http.cookiejar
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import auth  # noqa: E402
import db  # noqa: E402
from api.index import handler as vercel_handler  # noqa: E402
from server import VoyageHandler, _parse_optional_int  # noqa: E402


class _FakePgCursor:
    def __init__(self, log):
        self._log = log
        self._result = []

    def execute(self, sql, params=None):
        self._log.append(("execute", sql, params))
        if "RETURNING id" in sql:
            self._result = [{"id": 42}]
        else:
            self._result = [{"id": 1, "cnt": 3}]

    def executemany(self, sql, seq):
        self._log.append(("executemany", sql, seq))

    def fetchone(self):
        return self._result[0] if self._result else None

    def fetchall(self):
        return list(self._result)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakePgConn:
    def __init__(self):
        self.log = []
        self.committed = False
        self.closed = False

    def cursor(self):
        return _FakePgCursor(self.log)

    def commit(self):
        self.committed = True

    def rollback(self):
        pass

    def close(self):
        self.closed = True


def run_tests():
    # 1. SQL placeholder translation preserves '?' inside string literals
    translated = db._translate_sql_to_postgres("SELECT * FROM bookings WHERE booking_id = ? AND note = 'why?'")
    assert translated == "SELECT * FROM bookings WHERE booking_id = %s AND note = 'why?'", translated

    # 2. PostgreSQL DDL conversion
    for stmt in db.SCHEMA_STATEMENTS:
        pg_ddl = db._ddl_for_postgres(stmt)
        assert "AUTOINCREMENT" not in pg_ddl
        assert "SERIAL PRIMARY KEY" in pg_ddl
        assert " REAL " not in pg_ddl

    # 3. PostgresConnectionWrapper + insert_returning_id + _PostgresRow indexing
    fake_raw = _FakePgConn()
    pg_conn = db.PostgresConnectionWrapper(fake_raw)
    new_id = db.insert_returning_id(
        pg_conn,
        "INSERT INTO reviews (customer_name, location, rating, comment, trip_name, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        ("A", "Rajahmundry", 5.0, "Great", "Trip", "2026-12-05T14:00:00"),
    )
    assert new_id == 42
    assert "RETURNING id" in fake_raw.log[-1][1]
    assert "%s" in fake_raw.log[-1][1] and "?" not in fake_raw.log[-1][1]
    row = pg_conn.execute("SELECT COUNT(*) AS cnt FROM cars WHERE is_available = ?", (1,)).fetchone()
    assert row[0] == 1 or row["cnt"] == 3
    pg_conn.commit()
    pg_conn.close()
    assert fake_raw.committed and fake_raw.closed

    # 4. Vercel handler & config validation
    assert issubclass(vercel_handler, VoyageHandler)
    assert issubclass(vercel_handler, BaseHTTPRequestHandler)
    with open(os.path.join(ROOT_DIR, "vercel.json"), "r", encoding="utf-8") as f:
        vj = json.load(f)
    sources = [r["source"] for r in vj.get("rewrites", [])]
    assert "/api/(.*)" in sources
    assert "/static/(.*)" in sources

    with open(os.path.join(ROOT_DIR, "requirements.txt"), "r", encoding="utf-8") as f:
        reqs = f.read()
    assert "psycopg[binary]" in reqs

    # 5. Production secret guardrail
    old_vercel = os.environ.get("VERCEL")
    old_secret = os.environ.get("APP_SECRET_KEY")
    try:
        os.environ["VERCEL"] = "1"
        os.environ.pop("APP_SECRET_KEY", None)
        raised = False
        try:
            auth._get_secret_key()
        except RuntimeError:
            raised = True
        assert raised, "Expected RuntimeError when VERCEL=1 and APP_SECRET_KEY is unset"

        os.environ["APP_SECRET_KEY"] = "unit-test-prod-secret"
        tok = auth.create_session_token(1, "admin")
        payload = auth.verify_session_token(tok)
        assert payload and payload["uid"] == 1 and payload["role"] == "admin"
    finally:
        if old_vercel is None:
            os.environ.pop("VERCEL", None)
        else:
            os.environ["VERCEL"] = old_vercel
        if old_secret is None:
            os.environ.pop("APP_SECRET_KEY", None)
        else:
            os.environ["APP_SECRET_KEY"] = old_secret

    # 6. Admin UI must not expose demo password
    with open(os.path.join(ROOT_DIR, "static", "js", "admin.js"), "r", encoding="utf-8") as f:
        admin_js = f.read()
    assert "Admin@123" not in admin_js
    assert "Demo Admin Credentials" not in admin_js

    # 7. Optional car_id normalization unit & HTTP route regression tests
    assert _parse_optional_int({}, "car_id", 5) == 5
    assert _parse_optional_int({"car_id": ""}, "car_id", 5) is None
    assert _parse_optional_int({"car_id": "   "}, "car_id", 5) is None
    assert _parse_optional_int({"car_id": None}, "car_id", 5) is None
    assert _parse_optional_int({"car_id": 2}, "car_id", 5) == 2
    assert _parse_optional_int({"car_id": "3"}, "car_id", 5) == 3

    tmp_db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_compat_http.db")
    if os.path.exists(tmp_db):
        os.remove(tmp_db)
    old_db_path = db.DB_PATH
    db.DB_PATH = tmp_db
    db.init_db()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), VoyageHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"
    try:
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

        def req(method, path, body=None):
            data = json.dumps(body).encode("utf-8") if body is not None else None
            hdrs = {"Content-Type": "application/json"} if body is not None else {}
            r = urllib.request.Request(f"{base}{path}", data=data, headers=hdrs, method=method)
            try:
                with opener.open(r, timeout=5) as resp:
                    return resp.status, json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read().decode("utf-8"))

        st, _ = req("POST", "/api/auth/login", {"email": "surendra7997462@gmail.com", "password": "Admin@123"})
        assert st == 200

        # Tour: omit car_id -> preserves existing (1); empty/whitespace -> None; valid -> 2; invalid -> 400
        st, res = req("PUT", "/api/admin/tours/1", {"name": "Updated Tour"})
        assert st == 200 and res["tour"]["car_id"] == 1
        st, res = req("PUT", "/api/admin/tours/1", {"car_id": ""})
        assert st == 200 and res["tour"]["car_id"] is None
        st, res = req("PUT", "/api/admin/tours/1", {"car_id": "2"})
        assert st == 200 and res["tour"]["car_id"] == 2
        st, _ = req("PUT", "/api/admin/tours/1", {"car_id": "abc"})
        assert st == 400

        # Driver: omit car_id -> preserves existing (4); whitespace -> None; valid -> 3; invalid -> 400
        st, res = req("PUT", "/api/admin/drivers/1", {"experience_years": 11})
        assert st == 200 and res["driver"]["car_id"] == 4
        st, res = req("PUT", "/api/admin/drivers/1", {"car_id": "   "})
        assert st == 200 and res["driver"]["car_id"] is None
        st, res = req("PUT", "/api/admin/drivers/1", {"car_id": 3})
        assert st == 200 and res["driver"]["car_id"] == 3
        st, _ = req("PUT", "/api/admin/drivers/1", {"car_id": "xyz"})
        assert st == 400
    finally:
        srv.shutdown()
        srv.server_close()
        db.DB_PATH = old_db_path
        if os.path.exists(tmp_db):
            try:
                os.remove(tmp_db)
            except OSError:
                pass

    print("ALL POSTGRES & VERCEL COMPATIBILITY TESTS PASSED!")


if __name__ == "__main__":
    run_tests()
