"""End-to-end verification tests for Surendra Car Travels: map distance, exact fare, Rajahmundry pickup guard, no customer login."""

import http.cookiejar
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db
from server import VoyageHandler


def make_client(base_url: str):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def req(method: str, path: str, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        r = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
        try:
            with opener.open(r, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw) if raw.startswith("{") else raw
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8")
            return e.code, json.loads(raw) if raw.startswith("{") else raw

    return req


def run_tests():
    test_db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_e2e.db")
    if os.path.exists(test_db):
        os.remove(test_db)
    db.DB_PATH = test_db
    db.init_db()

    server = ThreadingHTTPServer(("127.0.0.1", 0), VoyageHandler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"

    try:
        cust = make_client(base)
        adm = make_client(base)

        # 1. Bootstrap, geo data, and exact car rates
        st, boot = cust("GET", "/api/bootstrap")
        assert st == 200 and len(boot["cars"]) >= 5 and len(boot["tours"]) >= 7
        assert boot["config"]["company_name"] == "Surendra Car Travels"
        assert "9390366266" in boot["config"]["company_whatsapp"]
        assert boot["config"]["company_email"] == "surendra7997462@gmail.com"
        assert len(boot["geo"]["pickups"]) >= 20
        rates = {c["name"]: c["per_km_rate"] for c in boot["cars"]}
        assert rates["Maruti Swift Dzire (White)"] == 16
        assert rates["Maruti Ertiga (White)"] == 18
        assert rates["Kia Carens (White)"] == 22
        assert rates["Toyota Innova Crysta (White)"] == 24
        assert rates["Mahindra Thar 4x4 (Black)"] == 22
        with urllib.request.urlopen(f"{base}/static/images/hero-godavari-bridge.jpg", timeout=5) as resp:
            assert resp.status == 200

        # 2. Customer registration & customer login endpoints removed
        st, _ = cust("POST", "/api/auth/register", {"name": "X", "email": "x@x.com", "phone": "9999999999", "password": "Password@123"})
        assert st == 404, f"Expected 404 for removed customer registration, got {st}"

        # 3. Map route distance & Rajahmundry pickup restriction
        st, bad_route = cust("POST", "/api/route-distance", {
            "pickup_location": "New Delhi",
            "destination": "Agra",
        })
        assert st == 400 and "Rajahmundry" in bad_route["error"]

        st, good_route = cust("POST", "/api/route-distance", {
            "pickup_location": "Rajahmundry City Center (Main Road)",
            "destination": "Vijayawada (Kanaka Durga Temple)",
        })
        assert st == 200 and good_route["pickup_valid"] is True and good_route["distance_km"] > 100

        # 4. Exact Round-Trip fare verification: max(2 * km, 250 * days) * per_km_rate + 300 * days
        map_km = good_route["distance_km"]  # Rajahmundry -> Vijayawada (~165 km one-way -> ~330 km round-trip > 250)
        st, est_dzire = cust("POST", "/api/estimate-price", {
            "car_id": 1, "distance_km": map_km, "days": 1, "pickup_date": "2026-12-10"
        })
        assert st == 200
        assert est_dzire["estimate"]["is_round_trip"] is True
        assert est_dzire["estimate"]["driver_fare"] == 300
        assert est_dzire["estimate"]["min_km_applied"] is False
        assert abs(est_dzire["estimate"]["estimated_price"] - round((map_km * 2 * 16) + 300, 2)) < 0.01

        # Short trip (< 125 km one-way -> < 250 km round-trip) enforces minimum 250 km/day
        st, est_min = cust("POST", "/api/estimate-price", {
            "car_id": 1, "distance_km": 40, "days": 1, "pickup_date": "2026-12-10"
        })
        assert st == 200
        assert est_min["estimate"]["min_km_applied"] is True
        assert est_min["estimate"]["billable_km"] == 250.0
        assert est_min["estimate"]["estimated_price"] == (250 * 16) + 300

        # 2-day trip enforces minimum 500 km + 600 driver fare (Ertiga = 18/km)
        st, est_2d = cust("POST", "/api/estimate-price", {
            "car_id": 2, "distance_km": 100, "days": 2, "pickup_date": "2026-12-10"
        })
        assert st == 200
        assert est_2d["estimate"]["billable_km"] == 500.0
        assert est_2d["estimate"]["estimated_price"] == (500 * 18) + 600

        # 5. Booking rejected if pickup is outside Rajahmundry
        st, bad_bk = cust("POST", "/api/bookings", {
            "pickup_location": "Mumbai", "destination": "Pune", "pickup_date": "2026-12-15",
            "pickup_time": "10:00", "passengers": 3, "car_id": 1, "car_type": "Sedan",
            "customer_name": "Sita", "customer_phone": "+919811122233"
        })
        assert st == 400 and "Rajahmundry" in bad_bk["error"]

        # 6. Valid Round-Trip booking from Rajahmundry without email, return_date, or requirements
        st, bk_res = cust("POST", "/api/bookings", {
            "pickup_location": "Rajahmundry Railway Station",
            "destination": "Annavaram Satyanarayana Swamy Temple",
            "pickup_date": "2026-12-15",
            "pickup_time": "10:00",
            "passengers": 4,
            "car_id": 2,
            "car_type": "MUV",
            "customer_name": "Sita Raman",
            "customer_phone": "+919811122233",
        })
        assert st == 201
        bid = bk_res["booking"]["booking_id"]
        assert bk_res["booking"]["trip_type"] == "Round-Trip"
        assert bk_res["booking"]["status"] == "Pending"
        assert bk_res["booking"]["driver"] is None
        billable = max(bk_res["booking"]["distance_km"] * 2, 250.0)
        expected_fare = round((billable * 18) + 300, 2)
        assert abs(bk_res["booking"]["estimated_price"] - expected_fare) < 0.01
        assert bk_res["booking"]["extra_charges"] == 300

        # 6b. Customer Review submission
        st, rev_res = cust("POST", "/api/reviews", {
            "customer_name": "Srinivas Rao", "location": "Kovvur", "rating": 5,
            "trip_name": "White Ertiga — Tirupati", "comment": "Very clean Ertiga and punctual pickup!"
        })
        assert st == 201 and rev_res["review"]["customer_name"] == "Srinivas Rao"
        st, rev_list = cust("GET", "/api/reviews")
        assert st == 200 and any(r["customer_name"] == "Srinivas Rao" for r in rev_list["reviews"])
        assert len(bk_res["notifications"]) == 3  # Admin email + Customer WA + Admin WA

        # 7. Track booking by Booking ID + phone (no email or login required)
        st, _ = cust("GET", f"/api/bookings/{bid}")
        assert st == 403
        st, trk = cust("GET", f"/api/bookings/{bid}?contact=9811122233")
        assert st == 200 and trk["booking"]["driver"] is None

        # 8. Admin login, confirm & assign driver -> driver contact revealed on track
        st, adm_login = adm("POST", "/api/auth/login", {"email": "surendra7997462@gmail.com", "password": "Admin@123"})
        assert st == 200 and adm_login["user"]["role"] == "admin"

        st, upd = adm("PUT", f"/api/admin/bookings/{bid}", {"status": "Confirmed", "driver_id": 3})
        assert st == 200 and upd["booking"]["driver"]["name"] == "Suresh Babu"

        st, trk2 = cust("GET", f"/api/bookings/{bid}?contact=9811122233")
        assert st == 200 and trk2["booking"]["driver"]["name"] == "Suresh Babu"
        assert "wa.me" in trk2["booking"]["driver"]["whatsapp_link"]

        print("ALL E2E TESTS PASSED SUCCESSFULLY!")
    finally:
        server.shutdown()
        server.server_close()
        if os.path.exists(test_db):
            try:
                os.remove(test_db)
            except OSError:
                pass


if __name__ == "__main__":
    run_tests()
