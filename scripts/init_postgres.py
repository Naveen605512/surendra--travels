"""Idempotent PostgreSQL schema creation and seeding for Neon."""

import argparse
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import db  # noqa: E402


def _load_env_local_if_needed() -> None:
    if os.environ.get("DATABASE_URL", "").strip():
        return
    env_path = os.path.join(ROOT_DIR, ".env.local")
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k == "DATABASE_URL" and v and not os.environ.get("DATABASE_URL"):
                os.environ["DATABASE_URL"] = v


def run_reference_only() -> None:
    conn = db.get_connection()
    pg = isinstance(conn, db.PostgresConnectionWrapper)
    try:
        for stmt in db.SCHEMA_STATEMENTS:
            conn.execute(db._ddl_for_postgres(stmt) if pg else stmt)

        ref_tables = ("cars", "tour_packages", "drivers", "pricing_config")
        existing = {
            t: conn.execute(f"SELECT COUNT(*) AS cnt FROM {t}").fetchone()["cnt"]
            for t in ref_tables
        }
        non_empty = {t: c for t, c in existing.items() if c > 0}
        if non_empty:
            conn.rollback()
            raise SystemExit(
                f"ABORTED: Reference tables already contain data: {non_empty}. "
                "Inspect existing records before seeding."
            )

        inserted = db.seed_reference_data(conn)
        conn.commit()
        print(f"Reference-only initialization succeeded: {inserted}")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize Neon PostgreSQL schema and seed data.")
    parser.add_argument(
        "--reference-only",
        action="store_true",
        help="Seed only cars, tour_packages, drivers, and pricing_config (no admin or sample transactional data).",
    )
    args = parser.parse_args()

    _load_env_local_if_needed()
    if not os.environ.get("DATABASE_URL", "").strip():
        raise SystemExit("ERROR: DATABASE_URL environment variable is not set.")

    if args.reference_only:
        run_reference_only()
        return

    if not os.environ.get("ADMIN_INITIAL_PASSWORD", "").strip():
        raise SystemExit("ERROR: ADMIN_INITIAL_PASSWORD environment variable must be set before seeding Neon.")

    db.init_db()
    print("Neon PostgreSQL schema initialized and reference data seeded (if empty).")


if __name__ == "__main__":
    main()
