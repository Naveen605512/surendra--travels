"""Main HTTP server, REST API endpoints, map routing guard, and static SPA serving for Surendra Car Travels."""

import json
import mimetypes
import os
import re
import secrets
import urllib.parse
from datetime import datetime
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional

from auth import (
    create_session_token,
    verify_password,
    verify_session_token,
)
from db import get_connection, get_pricing_config_map, init_db, insert_returning_id, row_to_dict, rows_to_list
from geo import INDIA_DESTINATIONS, RAJAHMUNDRY_CENTER, RAJAHMUNDRY_MAX_PICKUP_KM, RAJAHMUNDRY_PICKUPS, compute_route_info
from notifications import (
    build_wa_link,
    dispatch_booking_notifications,
    format_customer_whatsapp_booking_message,
)
from pricing import calculate_booking_price

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
SESSION_COOKIE_NAME = "vd_session"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _clean_user(user: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in user.items() if k != "password_hash"}


def _parse_optional_int(body: Dict[str, Any], key: str, default: Optional[int]) -> Optional[int]:
    """Return existing default when key is omitted, None when blank/None, or int otherwise."""
    if key not in body:
        return default
    val = body.get(key)
    if val is None:
        return None
    if isinstance(val, str) and not val.strip():
        return None
    return int(val)


def _generate_booking_id(conn) -> str:
    prefix = f"VD-{datetime.now().strftime('%Y%m%d')}"
    for _ in range(10):
        code = f"{prefix}-{secrets.randbelow(9000) + 1000}"
        exists = conn.execute("SELECT 1 FROM bookings WHERE booking_id = ?", (code,)).fetchone()
        if not exists:
            return code
    return f"{prefix}-{secrets.token_hex(3).upper()}"


def _serialize_booking(conn, row: Dict[str, Any], include_private_driver: bool = True) -> Dict[str, Any]:
    data = dict(row)
    car = None
    if data.get("car_id"):
        car_row = conn.execute("SELECT id, name, category, model, seating_capacity, per_km_rate, image_url FROM cars WHERE id = ?", (data["car_id"],)).fetchone()
        if car_row:
            car = row_to_dict(car_row)
    data["car"] = car

    tour = None
    if data.get("tour_package_id"):
        tour_row = conn.execute("SELECT id, name, category, duration, price FROM tour_packages WHERE id = ?", (data["tour_package_id"],)).fetchone()
        if tour_row:
            tour = row_to_dict(tour_row)
    data["tour_package"] = tour

    # Driver privacy: only expose assigned driver details when booking is Confirmed or Completed
    driver = None
    if data.get("driver_id") and (include_private_driver or data.get("status") in ("Confirmed", "Completed")):
        d_row = conn.execute(
            "SELECT id, name, phone, whatsapp_number, rating, experience_years, car_model, car_registration_number, profile_image FROM drivers WHERE id = ?",
            (data["driver_id"],),
        ).fetchone()
        if d_row:
            driver = row_to_dict(d_row)
            driver["whatsapp_link"] = build_wa_link(
                driver["whatsapp_number"] or driver["phone"],
                f"Hello {driver['name']}, I am {data['customer_name']} regarding Booking ID {data['booking_id']} on {data['pickup_date']} at {data['pickup_time']} from {data['pickup_location']}.",
            )
    if not include_private_driver and data.get("status") not in ("Confirmed", "Completed"):
        driver = None
    data["driver"] = driver

    cfg = get_pricing_config_map(conn)
    currency = cfg.get("currency_symbol", "₹")
    cust_msg = format_customer_whatsapp_booking_message(data, currency)
    data["whatsapp_customer_link"] = build_wa_link(cfg.get("company_whatsapp", ""), cust_msg)
    return data


class VoyageHandler(BaseHTTPRequestHandler):
    server_version = "SurendraToursHTTP/2.0"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, status: int, payload: Any, extra_headers: Optional[Dict[str, str]] = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > 2_000_000:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _get_current_user(self, conn) -> Optional[Dict[str, Any]]:
        cookie_hdr = self.headers.get("Cookie", "")
        if not cookie_hdr:
            return None
        jar = cookies.SimpleCookie()
        try:
            jar.load(cookie_hdr)
        except Exception:
            return None
        morsel = jar.get(SESSION_COOKIE_NAME)
        if not morsel:
            return None
        payload = verify_session_token(morsel.value)
        if not payload:
            return None
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (payload["uid"],)).fetchone()
        return row_to_dict(user_row) if user_row else None

    def _set_session_cookie_header(self, token: str, clear: bool = False) -> Dict[str, str]:
        is_https = bool(os.environ.get("VERCEL") or self.headers.get("X-Forwarded-Proto", "").lower() == "https")
        secure_flag = "; Secure" if is_https else ""
        if clear:
            return {"Set-Cookie": f"{SESSION_COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax{secure_flag}; Max-Age=0"}
        return {"Set-Cookie": f"{SESSION_COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax{secure_flag}; Max-Age=604800"}

    def _require_admin(self, conn) -> Optional[Dict[str, Any]]:
        user = self._get_current_user(conn)
        if not user:
            self._send_json(401, {"error": "Admin login required."})
            return None
        if user.get("role") != "admin":
            self._send_json(403, {"error": "Admin privileges required."})
            return None
        return user

    def _serve_static(self, rel_path: str) -> None:
        safe_path = os.path.normpath(rel_path).lstrip("\\/")
        full_path = os.path.abspath(os.path.join(STATIC_DIR, safe_path))
        if not full_path.startswith(os.path.abspath(STATIC_DIR)) or not os.path.isfile(full_path):
            self._send_json(404, {"error": "Asset not found"})
            return
        ctype, _ = mimetypes.guess_type(full_path)
        if full_path.endswith(".js"):
            ctype = "application/javascript; charset=utf-8"
        elif full_path.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        elif full_path.endswith(".html"):
            ctype = "text/html; charset=utf-8"
        with open(full_path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path.startswith("/static/"):
            self._serve_static(path[len("/static/"):])
            return

        if not path.startswith("/api/"):
            self._serve_static("index.html")
            return

        conn = get_connection()
        try:
            self._handle_api_get(path, query, conn)
        except ValueError:
            self._send_json(400, {"error": "Invalid request parameter."})
        except Exception:
            self._send_json(500, {"error": "Internal server error."})
        finally:
            conn.close()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self._read_json()
        conn = get_connection()
        try:
            self._handle_api_post(path, body, conn)
        except ValueError:
            self._send_json(400, {"error": "Invalid request parameter."})
        except Exception:
            self._send_json(500, {"error": "Internal server error."})
        finally:
            conn.close()

    def do_PUT(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self._read_json()
        conn = get_connection()
        try:
            self._handle_api_put(path, body, conn)
        except ValueError:
            self._send_json(400, {"error": "Invalid request parameter."})
        except Exception:
            self._send_json(500, {"error": "Internal server error."})
        finally:
            conn.close()

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        conn = get_connection()
        try:
            self._handle_api_delete(path, conn)
        except ValueError:
            self._send_json(400, {"error": "Invalid request parameter."})
        except Exception:
            self._send_json(500, {"error": "Internal server error."})
        finally:
            conn.close()

    # -------------------- GET Handlers --------------------
    def _handle_api_get(self, path: str, query: Dict[str, list], conn) -> None:
        if path == "/api/health":
            self._send_json(200, {"status": "ok"})
            return

        if path == "/api/bootstrap":
            cars = rows_to_list(conn.execute("SELECT * FROM cars ORDER BY id ASC").fetchall())
            for c in cars:
                c["features"] = json.loads(c.get("features_json") or "[]")
            tours = rows_to_list(conn.execute("SELECT * FROM tour_packages WHERE is_active = 1 ORDER BY is_popular DESC, id ASC").fetchall())
            for t in tours:
                t["highlights"] = json.loads(t.get("highlights_json") or "[]")
            reviews = rows_to_list(conn.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall())
            cfg = get_pricing_config_map(conn)
            user = self._get_current_user(conn)
            self._send_json(200, {
                "cars": cars,
                "tours": tours,
                "reviews": reviews,
                "config": cfg,
                "user": _clean_user(user) if user and user.get("role") == "admin" else None,
                "geo": {
                    "rajahmundry_center": {"lat": RAJAHMUNDRY_CENTER[0], "lng": RAJAHMUNDRY_CENTER[1]},
                    "max_pickup_km": RAJAHMUNDRY_MAX_PICKUP_KM,
                    "pickups": RAJAHMUNDRY_PICKUPS,
                    "destinations": [{"name": k, "lat": v[0], "lng": v[1]} for k, v in INDIA_DESTINATIONS.items()],
                },
            })
            return

        if path == "/api/tours":
            tours = rows_to_list(conn.execute("SELECT * FROM tour_packages WHERE is_active = 1 ORDER BY is_popular DESC, id ASC").fetchall())
            for t in tours:
                t["highlights"] = json.loads(t.get("highlights_json") or "[]")
            self._send_json(200, {"tours": tours})
            return

        if path == "/api/cars":
            cars = rows_to_list(conn.execute("SELECT * FROM cars ORDER BY id ASC").fetchall())
            for c in cars:
                c["features"] = json.loads(c.get("features_json") or "[]")
            self._send_json(200, {"cars": cars})
            return

        if path == "/api/reviews":
            reviews = rows_to_list(conn.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall())
            self._send_json(200, {"reviews": reviews})
            return

        if path == "/api/auth/me":
            user = self._get_current_user(conn)
            self._send_json(200, {"user": _clean_user(user) if user and user.get("role") == "admin" else None})
            return

        if path.startswith("/api/bookings/"):
            booking_id = path[len("/api/bookings/"):].strip()
            row = conn.execute("SELECT * FROM bookings WHERE UPPER(booking_id) = UPPER(?)", (booking_id,)).fetchone()
            if not row:
                self._send_json(404, {"error": f"No booking found with ID '{booking_id}'."})
                return
            booking_dict = dict(row)
            user = self._get_current_user(conn)
            contact = (query.get("contact", [""])[0] or "").strip().lower()
            is_admin = bool(user and user.get("role") == "admin")
            contact_matches = bool(
                contact and (
                    contact == booking_dict["customer_email"].lower()
                    or "".join(ch for ch in contact if ch.isdigit())[-8:]
                    == "".join(ch for ch in booking_dict["customer_phone"] if ch.isdigit())[-8:]
                    and len("".join(ch for ch in contact if ch.isdigit())) >= 6
                )
            )
            if not (is_admin or contact_matches):
                self._send_json(403, {"error": "Please enter the booking email or phone number used during reservation to view full details."})
                return
            serialized = _serialize_booking(conn, booking_dict, include_private_driver=is_admin)
            self._send_json(200, {"booking": serialized})
            return

        # -------------------- Admin GET --------------------
        if path == "/api/admin/overview":
            if not self._require_admin(conn):
                return
            today = datetime.now().strftime("%Y-%m-%d")
            total_bookings = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
            todays_bookings = conn.execute("SELECT COUNT(*) FROM bookings WHERE pickup_date = ?", (today,)).fetchone()[0]
            upcoming_trips = conn.execute(
                "SELECT COUNT(*) FROM bookings WHERE status IN ('Pending', 'Confirmed') AND pickup_date >= ?",
                (today,),
            ).fetchone()[0]
            completed_trips = conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'Completed'").fetchone()[0]
            cancelled_bookings = conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'Cancelled'").fetchone()[0]
            total_revenue = conn.execute(
                "SELECT COALESCE(SUM(estimated_price), 0) FROM bookings WHERE status IN ('Confirmed', 'Completed')"
            ).fetchone()[0]
            unique_customers = conn.execute("SELECT COUNT(DISTINCT LOWER(customer_phone)) FROM bookings").fetchone()[0]
            new_messages = conn.execute("SELECT COUNT(*) FROM contact_messages WHERE status = 'New'").fetchone()[0]

            recent_rows = conn.execute("SELECT * FROM bookings ORDER BY id DESC LIMIT 10").fetchall()
            recent_bookings = [_serialize_booking(conn, dict(r), include_private_driver=True) for r in recent_rows]

            self._send_json(200, {
                "stats": {
                    "total_bookings": total_bookings,
                    "todays_bookings": todays_bookings,
                    "upcoming_trips": upcoming_trips,
                    "completed_trips": completed_trips,
                    "cancelled_bookings": cancelled_bookings,
                    "total_revenue": round(float(total_revenue), 2),
                    "total_customers": unique_customers,
                    "new_messages": new_messages,
                },
                "recent_bookings": recent_bookings,
            })
            return

        if path == "/api/admin/bookings":
            if not self._require_admin(conn):
                return
            rows = conn.execute("SELECT * FROM bookings ORDER BY id DESC").fetchall()
            bookings = [_serialize_booking(conn, dict(r), include_private_driver=True) for r in rows]
            self._send_json(200, {"bookings": bookings})
            return

        if path == "/api/admin/tours":
            if not self._require_admin(conn):
                return
            tours = rows_to_list(conn.execute("SELECT * FROM tour_packages ORDER BY id DESC").fetchall())
            for t in tours:
                t["highlights"] = json.loads(t.get("highlights_json") or "[]")
            self._send_json(200, {"tours": tours})
            return

        if path == "/api/admin/cars":
            if not self._require_admin(conn):
                return
            cars = rows_to_list(conn.execute("SELECT * FROM cars ORDER BY id DESC").fetchall())
            for c in cars:
                c["features"] = json.loads(c.get("features_json") or "[]")
            self._send_json(200, {"cars": cars})
            return

        if path == "/api/admin/drivers":
            if not self._require_admin(conn):
                return
            drivers = rows_to_list(conn.execute("SELECT * FROM drivers ORDER BY id DESC").fetchall())
            self._send_json(200, {"drivers": drivers})
            return

        if path == "/api/admin/customers":
            if not self._require_admin(conn):
                return
            rows = conn.execute(
                """SELECT MAX(customer_name) AS name,
                          MAX(customer_email) AS email,
                          MAX(customer_phone) AS phone,
                          MAX(pickup_location) AS address,
                          COUNT(id) AS booking_count,
                          COALESCE(SUM(CASE WHEN status != 'Cancelled' THEN estimated_price ELSE 0 END), 0) AS total_spent,
                          MIN(created_at) AS created_at
                   FROM bookings
                   GROUP BY LOWER(customer_phone)
                   ORDER BY MAX(id) DESC"""
            ).fetchall()
            self._send_json(200, {"customers": rows_to_list(rows)})
            return

        if path == "/api/admin/pricing":
            if not self._require_admin(conn):
                return
            items = rows_to_list(conn.execute("SELECT * FROM pricing_config ORDER BY id ASC").fetchall())
            self._send_json(200, {"items": items})
            return

        if path == "/api/admin/messages":
            if not self._require_admin(conn):
                return
            msgs = rows_to_list(conn.execute("SELECT * FROM contact_messages ORDER BY id DESC").fetchall())
            self._send_json(200, {"messages": msgs})
            return

        if path == "/api/admin/notifications":
            if not self._require_admin(conn):
                return
            logs = rows_to_list(conn.execute("SELECT * FROM notifications_log ORDER BY id DESC LIMIT 100").fetchall())
            self._send_json(200, {"notifications": logs})
            return

        self._send_json(404, {"error": "Endpoint not found"})

    # -------------------- POST Handlers --------------------
    def _handle_api_post(self, path: str, body: Dict[str, Any], conn) -> None:
        if path == "/api/route-distance":
            info = compute_route_info(
                pickup_name=str(body.get("pickup_location") or ""),
                dest_name=str(body.get("destination") or ""),
                pickup_lat=body.get("pickup_lat"),
                pickup_lng=body.get("pickup_lng"),
                dest_lat=body.get("dest_lat"),
                dest_lng=body.get("dest_lng"),
            )
            if not info.get("ok"):
                self._send_json(400, info)
                return
            self._send_json(200, info)
            return

        if path == "/api/estimate-price":
            car_id = body.get("car_id")
            car_type = body.get("car_type", "Sedan")
            car = None
            if car_id:
                car = conn.execute("SELECT * FROM cars WHERE id = ?", (car_id,)).fetchone()
            if not car:
                car = conn.execute("SELECT * FROM cars WHERE category = ? LIMIT 1", (car_type,)).fetchone()
            if not car:
                car = conn.execute("SELECT * FROM cars LIMIT 1").fetchone()
            if not car:
                self._send_json(400, {"error": "No cars available"})
                return

            tour = None
            if body.get("tour_package_id"):
                t_row = conn.execute("SELECT * FROM tour_packages WHERE id = ?", (body["tour_package_id"],)).fetchone()
                if t_row:
                    tour = row_to_dict(t_row)

            cfg = get_pricing_config_map(conn)
            estimate = calculate_booking_price(
                car=row_to_dict(car),
                pricing_cfg=cfg,
                trip_type="Round-Trip",
                distance_km=float(body.get("distance_km") or 20),
                pickup_date=body.get("pickup_date", datetime.now().strftime("%Y-%m-%d")),
                return_date="",
                pickup_time=body.get("pickup_time", "09:00"),
                tour_package=None,
                days=int(body.get("days") or 1),
            )
            self._send_json(200, {"estimate": estimate})
            return

        if path == "/api/bookings":
            required = ["pickup_location", "destination", "pickup_date", "pickup_time", "customer_name", "customer_phone"]
            missing = [f for f in required if not str(body.get(f, "")).strip()]
            if missing:
                self._send_json(400, {"error": f"Please fill all required fields: {', '.join(missing)}"})
                return

            email = str(body.get("customer_email") or "").strip()
            if email and not EMAIL_RE.match(email):
                self._send_json(400, {"error": "Please enter a valid email address."})
                return

            phone_digits = "".join(ch for ch in str(body["customer_phone"]) if ch.isdigit())
            if len(phone_digits) < 8:
                self._send_json(400, {"error": "Please enter a valid phone number (at least 8 digits)."})
                return

            # Enforce Rajahmundry-only pickup & compute authoritative map distance
            route_info = compute_route_info(
                pickup_name=str(body["pickup_location"]).strip(),
                dest_name=str(body["destination"]).strip(),
                pickup_lat=body.get("pickup_lat"),
                pickup_lng=body.get("pickup_lng"),
                dest_lat=body.get("dest_lat"),
                dest_lng=body.get("dest_lng"),
            )
            if not route_info.get("ok"):
                self._send_json(400, {"error": route_info.get("error", "Pickup is only available near Rajahmundry.")})
                return

            try:
                passengers = int(body.get("passengers") or 1)
            except (ValueError, TypeError):
                passengers = 1
            if passengers < 1:
                self._send_json(400, {"error": "Number of passengers must be at least 1."})
                return

            car_id = body.get("car_id")
            car_type = str(body.get("car_type") or "Sedan").strip()
            car_row = None
            if car_id:
                car_row = conn.execute("SELECT * FROM cars WHERE id = ?", (car_id,)).fetchone()
            if not car_row:
                car_row = conn.execute("SELECT * FROM cars WHERE category = ? AND is_available = 1 LIMIT 1", (car_type,)).fetchone()
            if not car_row:
                car_row = conn.execute("SELECT * FROM cars WHERE category = ? LIMIT 1", (car_type,)).fetchone()
            if not car_row:
                self._send_json(400, {"error": "Selected car is unavailable."})
                return
            car = row_to_dict(car_row)

            if passengers > int(car["seating_capacity"]):
                self._send_json(400, {
                    "error": f"{car['name']} seats up to {car['seating_capacity']} passengers. Please select a larger vehicle."
                })
                return

            tour = None
            tour_id = body.get("tour_package_id")
            if tour_id:
                t_row = conn.execute("SELECT * FROM tour_packages WHERE id = ?", (tour_id,)).fetchone()
                if t_row:
                    tour = row_to_dict(t_row)

            trip_type = "Round-Trip"
            # Use exact map distance computed server-side
            distance_km = float(route_info["distance_km"])
            return_date = ""

            cfg = get_pricing_config_map(conn)
            estimate = calculate_booking_price(
                car=car,
                pricing_cfg=cfg,
                trip_type=trip_type,
                distance_km=distance_km,
                pickup_date=str(body["pickup_date"]).strip(),
                return_date="",
                pickup_time=str(body["pickup_time"]).strip(),
                tour_package=None,
                days=int(body.get("days") or 1),
            )

            booking_id = _generate_booking_id(conn)
            now = datetime.now().isoformat(timespec="seconds")

            conn.execute(
                """INSERT INTO bookings (
                       booking_id, user_id, tour_package_id, trip_type, pickup_location, destination,
                       pickup_date, pickup_time, return_date, distance_km, passengers, car_type, car_id,
                       customer_name, customer_phone, customer_email, additional_requirements,
                       base_amount, distance_amount, extra_charges, discount_amount, tax_amount, estimated_price,
                       status, driver_id, created_at, updated_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    booking_id,
                    None,
                    None,
                    trip_type,
                    str(body["pickup_location"]).strip(),
                    str(body["destination"]).strip(),
                    str(body["pickup_date"]).strip(),
                    str(body["pickup_time"]).strip(),
                    return_date,
                    estimate["distance_km"],
                    passengers,
                    car["category"],
                    car["id"],
                    str(body["customer_name"]).strip(),
                    str(body["customer_phone"]).strip(),
                    email,
                    "",
                    estimate["base_amount"],
                    estimate["distance_amount"],
                    estimate["extra_charges"],
                    estimate["discount_amount"],
                    estimate["tax_amount"],
                    estimate["estimated_price"],
                    "Pending",
                    None,
                    now,
                    now,
                ),
            )
            conn.commit()

            created_row = row_to_dict(conn.execute("SELECT * FROM bookings WHERE booking_id = ?", (booking_id,)).fetchone())
            notifs = dispatch_booking_notifications(conn, created_row, driver=None, event_type="new_booking")
            serialized = _serialize_booking(conn, created_row, include_private_driver=False)
            self._send_json(201, {
                "message": "Booking submitted successfully! Confirmation notifications have been triggered.",
                "booking": serialized,
                "notifications": notifs,
                "route": route_info,
            })
            return

        if path == "/api/reviews":
            name = str(body.get("customer_name", "")).strip()
            location = str(body.get("location", "Rajahmundry")).strip() or "Rajahmundry"
            trip_name = str(body.get("trip_name", "Round-Trip Car Ride")).strip() or "Round-Trip Car Ride"
            comment = str(body.get("comment", "")).strip()
            try:
                rating = float(body.get("rating", 5))
            except (TypeError, ValueError):
                rating = 5.0
            rating = min(5.0, max(1.0, round(rating, 1)))
            if not name or not comment:
                self._send_json(400, {"error": "Please enter your name and review comment."})
                return
            now = datetime.now().isoformat(timespec="seconds")
            new_id = insert_returning_id(
                conn,
                "INSERT INTO reviews (customer_name, location, rating, comment, trip_name, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (name, location, rating, comment, trip_name, now),
            )
            conn.commit()
            review = row_to_dict(conn.execute("SELECT * FROM reviews WHERE id = ?", (new_id,)).fetchone())
            self._send_json(201, {"review": review, "message": "Thank you! Your review has been published."})
            return

        if path == "/api/contact":
            name = str(body.get("name", "")).strip()
            email = str(body.get("email", "")).strip()
            phone = str(body.get("phone", "")).strip()
            subject = str(body.get("subject", "General Inquiry")).strip() or "General Inquiry"
            message = str(body.get("message", "")).strip()
            if not name or not email or not message:
                self._send_json(400, {"error": "Name, email, and message are required."})
                return
            if not EMAIL_RE.match(email):
                self._send_json(400, {"error": "Please enter a valid email address."})
                return
            now = datetime.now().isoformat(timespec="seconds")
            conn.execute(
                "INSERT INTO contact_messages (name, email, phone, subject, message, status, created_at) VALUES (?, ?, ?, ?, ?, 'New', ?)",
                (name, email, phone, subject, message, now),
            )
            conn.commit()
            self._send_json(201, {"message": "Thank you for contacting us! Our travel desk will get back to you shortly."})
            return

        # -------------------- Admin Auth Only --------------------
        if path == "/api/auth/login":
            email = str(body.get("email", "")).strip().lower()
            password = str(body.get("password", ""))
            if not email or not password:
                self._send_json(400, {"error": "Email and password are required."})
                return
            user_row = conn.execute("SELECT * FROM users WHERE LOWER(email) = ? AND role = 'admin'", (email,)).fetchone()
            if not user_row or not verify_password(password, user_row["password_hash"]):
                self._send_json(401, {"error": "Invalid admin email or password."})
                return
            user = row_to_dict(user_row)
            token = create_session_token(user["id"], user["role"])
            self._send_json(200, {"user": _clean_user(user)}, self._set_session_cookie_header(token))
            return

        if path == "/api/auth/logout":
            self._send_json(200, {"message": "Logged out."}, self._set_session_cookie_header("", clear=True))
            return

        # -------------------- Admin POST --------------------
        if path == "/api/admin/tours":
            if not self._require_admin(conn):
                return
            name = str(body.get("name", "")).strip()
            if not name:
                self._send_json(400, {"error": "Tour name is required."})
                return
            now = datetime.now().isoformat(timespec="seconds")
            highlights = body.get("highlights") or []
            if isinstance(highlights, str):
                highlights = [h.strip() for h in highlights.split(",") if h.strip()]
            new_id = insert_returning_id(
                conn,
                """INSERT INTO tour_packages (name, category, starting_location, destination, duration, distance_km,
                   car_type, car_id, price, description, highlights_json, image_url, is_popular, is_active, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    name,
                    str(body.get("category") or "One-Day Trip"),
                    str(body.get("starting_location") or "Rajahmundry City Center (Main Road)"),
                    str(body.get("destination") or "Scenic Destination"),
                    str(body.get("duration") or "1 Day"),
                    float(body.get("distance_km") or 100),
                    str(body.get("car_type") or "Sedan"),
                    body.get("car_id") or None,
                    float(body.get("price") or 2500),
                    str(body.get("description") or ""),
                    json.dumps(highlights),
                    str(body.get("image_url") or "/static/images/tour-city.jpg"),
                    1 if body.get("is_popular", True) else 0,
                    1 if body.get("is_active", True) else 0,
                    now,
                ),
            )
            conn.commit()
            tour = row_to_dict(conn.execute("SELECT * FROM tour_packages WHERE id = ?", (new_id,)).fetchone())
            tour["highlights"] = json.loads(tour["highlights_json"] or "[]")
            self._send_json(201, {"tour": tour})
            return

        if path == "/api/admin/cars":
            if not self._require_admin(conn):
                return
            name = str(body.get("name", "")).strip()
            if not name:
                self._send_json(400, {"error": "Car name is required."})
                return
            now = datetime.now().isoformat(timespec="seconds")
            features = body.get("features") or []
            if isinstance(features, str):
                features = [f.strip() for f in features.split(",") if f.strip()]
            new_id = insert_returning_id(
                conn,
                """INSERT INTO cars (name, category, model, seating_capacity, transmission, fuel_type, ac,
                   base_fare, per_km_rate, daily_rate, registration_number, image_url, features_json, is_available, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    name,
                    str(body.get("category") or "Sedan"),
                    str(body.get("model") or name),
                    int(body.get("seating_capacity") or 4),
                    str(body.get("transmission") or "Automatic"),
                    str(body.get("fuel_type") or "Petrol"),
                    1 if body.get("ac", True) else 0,
                    float(body.get("base_fare") or 0),
                    float(body.get("per_km_rate") or 15),
                    float(body.get("daily_rate") or 2200),
                    str(body.get("registration_number") or "AP-05-ST-0000"),
                    str(body.get("image_url") or "/static/images/car-dzire-white.jpg"),
                    json.dumps(features),
                    1 if body.get("is_available", True) else 0,
                    now,
                ),
            )
            conn.commit()
            car = row_to_dict(conn.execute("SELECT * FROM cars WHERE id = ?", (new_id,)).fetchone())
            car["features"] = json.loads(car["features_json"] or "[]")
            self._send_json(201, {"car": car})
            return

        if path == "/api/admin/drivers":
            if not self._require_admin(conn):
                return
            name = str(body.get("name", "")).strip()
            phone = str(body.get("phone", "")).strip()
            if not name or not phone:
                self._send_json(400, {"error": "Driver name and phone are required."})
                return
            now = datetime.now().isoformat(timespec="seconds")
            new_id = insert_returning_id(
                conn,
                """INSERT INTO drivers (name, phone, whatsapp_number, license_number, experience_years, rating,
                   car_model, car_registration_number, car_id, profile_image, is_available, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    name,
                    phone,
                    str(body.get("whatsapp_number") or phone),
                    str(body.get("license_number") or "DL-PENDING"),
                    int(body.get("experience_years") or 5),
                    float(body.get("rating") or 4.9),
                    str(body.get("car_model") or "Sedan"),
                    str(body.get("car_registration_number") or "AP-05-ST-1000"),
                    body.get("car_id") or None,
                    str(body.get("profile_image") or ""),
                    1 if body.get("is_available", True) else 0,
                    now,
                ),
            )
            conn.commit()
            driver = row_to_dict(conn.execute("SELECT * FROM drivers WHERE id = ?", (new_id,)).fetchone())
            self._send_json(201, {"driver": driver})
            return

        if path.startswith("/api/admin/bookings/") and path.endswith("/notify"):
            if not self._require_admin(conn):
                return
            booking_id = path[len("/api/admin/bookings/"):-len("/notify")].strip("/")
            b_row = conn.execute("SELECT * FROM bookings WHERE booking_id = ?", (booking_id,)).fetchone()
            if not b_row:
                self._send_json(404, {"error": "Booking not found."})
                return
            b_dict = row_to_dict(b_row)
            d_dict = None
            if b_dict.get("driver_id"):
                d_row = conn.execute("SELECT * FROM drivers WHERE id = ?", (b_dict["driver_id"],)).fetchone()
                if d_row:
                    d_dict = row_to_dict(d_row)
            notifs = dispatch_booking_notifications(
                conn,
                b_dict,
                driver=d_dict,
                event_type="driver_assigned" if d_dict and b_dict["status"] == "Confirmed" else "status_update",
            )
            self._send_json(200, {"message": "Notifications dispatched.", "notifications": notifs})
            return

        self._send_json(404, {"error": "Endpoint not found"})

    # -------------------- PUT Handlers --------------------
    def _handle_api_put(self, path: str, body: Dict[str, Any], conn) -> None:
        if path.startswith("/api/admin/bookings/"):
            if not self._require_admin(conn):
                return
            booking_id = path[len("/api/admin/bookings/"):].strip("/")
            existing = conn.execute("SELECT * FROM bookings WHERE booking_id = ?", (booking_id,)).fetchone()
            if not existing:
                self._send_json(404, {"error": "Booking not found."})
                return
            prev = row_to_dict(existing)

            new_status = body.get("status", prev["status"])
            if new_status not in ("Pending", "Confirmed", "Completed", "Cancelled"):
                self._send_json(400, {"error": "Invalid booking status."})
                return

            driver_id = body.get("driver_id", prev["driver_id"])
            if driver_id == "" or driver_id is None:
                driver_id = None
            else:
                driver_id = int(driver_id)
                d_exists = conn.execute("SELECT * FROM drivers WHERE id = ?", (driver_id,)).fetchone()
                if not d_exists:
                    self._send_json(400, {"error": "Selected driver does not exist."})
                    return
                if new_status == "Pending":
                    new_status = "Confirmed"

            est_price = float(body.get("estimated_price", prev["estimated_price"]))
            now = datetime.now().isoformat(timespec="seconds")
            conn.execute(
                "UPDATE bookings SET status = ?, driver_id = ?, estimated_price = ?, updated_at = ? WHERE booking_id = ?",
                (new_status, driver_id, est_price, now, booking_id),
            )
            conn.commit()

            updated = row_to_dict(conn.execute("SELECT * FROM bookings WHERE booking_id = ?", (booking_id,)).fetchone())
            driver_dict = None
            if updated.get("driver_id"):
                d_row = conn.execute("SELECT * FROM drivers WHERE id = ?", (updated["driver_id"],)).fetchone()
                if d_row:
                    driver_dict = row_to_dict(d_row)

            if prev["driver_id"] != updated["driver_id"] and driver_dict and updated["status"] == "Confirmed":
                dispatch_booking_notifications(conn, updated, driver=driver_dict, event_type="driver_assigned")
            elif prev["status"] != updated["status"]:
                dispatch_booking_notifications(conn, updated, driver=driver_dict, event_type="status_update")

            self._send_json(200, {"booking": _serialize_booking(conn, updated, include_private_driver=True)})
            return

        if path.startswith("/api/admin/tours/"):
            if not self._require_admin(conn):
                return
            tour_id = int(path[len("/api/admin/tours/"):].strip("/"))
            existing = conn.execute("SELECT * FROM tour_packages WHERE id = ?", (tour_id,)).fetchone()
            if not existing:
                self._send_json(404, {"error": "Tour package not found."})
                return
            prev = row_to_dict(existing)
            highlights = body.get("highlights")
            if highlights is None:
                h_json = prev["highlights_json"]
            elif isinstance(highlights, str):
                h_json = json.dumps([h.strip() for h in highlights.split(",") if h.strip()])
            else:
                h_json = json.dumps(highlights)

            conn.execute(
                """UPDATE tour_packages SET name = ?, category = ?, starting_location = ?, destination = ?,
                   duration = ?, distance_km = ?, car_type = ?, car_id = ?, price = ?, description = ?,
                   highlights_json = ?, image_url = ?, is_popular = ?, is_active = ? WHERE id = ?""",
                (
                    body.get("name", prev["name"]),
                    body.get("category", prev["category"]),
                    body.get("starting_location", prev["starting_location"]),
                    body.get("destination", prev["destination"]),
                    body.get("duration", prev["duration"]),
                    float(body.get("distance_km", prev["distance_km"])),
                    body.get("car_type", prev["car_type"]),
                    _parse_optional_int(body, "car_id", prev["car_id"]),
                    float(body.get("price", prev["price"])),
                    body.get("description", prev["description"]),
                    h_json,
                    body.get("image_url", prev["image_url"]),
                    1 if body.get("is_popular", prev["is_popular"]) else 0,
                    1 if body.get("is_active", prev["is_active"]) else 0,
                    tour_id,
                ),
            )
            conn.commit()
            tour = row_to_dict(conn.execute("SELECT * FROM tour_packages WHERE id = ?", (tour_id,)).fetchone())
            tour["highlights"] = json.loads(tour["highlights_json"] or "[]")
            self._send_json(200, {"tour": tour})
            return

        if path.startswith("/api/admin/cars/"):
            if not self._require_admin(conn):
                return
            car_id = int(path[len("/api/admin/cars/"):].strip("/"))
            existing = conn.execute("SELECT * FROM cars WHERE id = ?", (car_id,)).fetchone()
            if not existing:
                self._send_json(404, {"error": "Car not found."})
                return
            prev = row_to_dict(existing)
            features = body.get("features")
            if features is None:
                f_json = prev["features_json"]
            elif isinstance(features, str):
                f_json = json.dumps([f.strip() for f in features.split(",") if f.strip()])
            else:
                f_json = json.dumps(features)

            conn.execute(
                """UPDATE cars SET name = ?, category = ?, model = ?, seating_capacity = ?, transmission = ?,
                   fuel_type = ?, ac = ?, base_fare = ?, per_km_rate = ?, daily_rate = ?,
                   registration_number = ?, image_url = ?, features_json = ?, is_available = ? WHERE id = ?""",
                (
                    body.get("name", prev["name"]),
                    body.get("category", prev["category"]),
                    body.get("model", prev["model"]),
                    int(body.get("seating_capacity", prev["seating_capacity"])),
                    body.get("transmission", prev["transmission"]),
                    body.get("fuel_type", prev["fuel_type"]),
                    1 if body.get("ac", prev["ac"]) else 0,
                    float(body.get("base_fare", prev["base_fare"])),
                    float(body.get("per_km_rate", prev["per_km_rate"])),
                    float(body.get("daily_rate", prev["daily_rate"])),
                    body.get("registration_number", prev["registration_number"]),
                    body.get("image_url", prev["image_url"]),
                    f_json,
                    1 if body.get("is_available", prev["is_available"]) else 0,
                    car_id,
                ),
            )
            conn.commit()
            car = row_to_dict(conn.execute("SELECT * FROM cars WHERE id = ?", (car_id,)).fetchone())
            car["features"] = json.loads(car["features_json"] or "[]")
            self._send_json(200, {"car": car})
            return

        if path.startswith("/api/admin/drivers/"):
            if not self._require_admin(conn):
                return
            driver_id = int(path[len("/api/admin/drivers/"):].strip("/"))
            existing = conn.execute("SELECT * FROM drivers WHERE id = ?", (driver_id,)).fetchone()
            if not existing:
                self._send_json(404, {"error": "Driver not found."})
                return
            prev = row_to_dict(existing)
            conn.execute(
                """UPDATE drivers SET name = ?, phone = ?, whatsapp_number = ?, license_number = ?,
                   experience_years = ?, rating = ?, car_model = ?, car_registration_number = ?,
                   car_id = ?, is_available = ? WHERE id = ?""",
                (
                    body.get("name", prev["name"]),
                    body.get("phone", prev["phone"]),
                    body.get("whatsapp_number", prev["whatsapp_number"]),
                    body.get("license_number", prev["license_number"]),
                    int(body.get("experience_years", prev["experience_years"])),
                    float(body.get("rating", prev["rating"])),
                    body.get("car_model", prev["car_model"]),
                    body.get("car_registration_number", prev["car_registration_number"]),
                    _parse_optional_int(body, "car_id", prev["car_id"]),
                    1 if body.get("is_available", prev["is_available"]) else 0,
                    driver_id,
                ),
            )
            conn.commit()
            driver = row_to_dict(conn.execute("SELECT * FROM drivers WHERE id = ?", (driver_id,)).fetchone())
            self._send_json(200, {"driver": driver})
            return

        if path == "/api/admin/pricing":
            if not self._require_admin(conn):
                return
            updates = body.get("updates", {})
            now = datetime.now().isoformat(timespec="seconds")
            for k, v in updates.items():
                conn.execute("UPDATE pricing_config SET value = ?, updated_at = ? WHERE key = ?", (str(v), now, str(k)))
            conn.commit()
            items = rows_to_list(conn.execute("SELECT * FROM pricing_config ORDER BY id ASC").fetchall())
            self._send_json(200, {"items": items, "message": "Pricing & configuration updated."})
            return

        if path.startswith("/api/admin/messages/"):
            if not self._require_admin(conn):
                return
            msg_id = int(path[len("/api/admin/messages/"):].strip("/"))
            status = body.get("status", "Replied")
            reply = body.get("admin_reply", "")
            conn.execute("UPDATE contact_messages SET status = ?, admin_reply = ? WHERE id = ?", (status, reply, msg_id))
            conn.commit()
            msg = row_to_dict(conn.execute("SELECT * FROM contact_messages WHERE id = ?", (msg_id,)).fetchone())
            self._send_json(200, {"message_item": msg})
            return

        self._send_json(404, {"error": "Endpoint not found"})

    # -------------------- DELETE Handlers --------------------
    def _handle_api_delete(self, path: str, conn) -> None:
        if path.startswith("/api/admin/tours/"):
            if not self._require_admin(conn):
                return
            tour_id = int(path[len("/api/admin/tours/"):].strip("/"))
            conn.execute("DELETE FROM tour_packages WHERE id = ?", (tour_id,))
            conn.commit()
            self._send_json(200, {"deleted": True})
            return

        if path.startswith("/api/admin/cars/"):
            if not self._require_admin(conn):
                return
            car_id = int(path[len("/api/admin/cars/"):].strip("/"))
            conn.execute("DELETE FROM cars WHERE id = ?", (car_id,))
            conn.commit()
            self._send_json(200, {"deleted": True})
            return

        if path.startswith("/api/admin/drivers/"):
            if not self._require_admin(conn):
                return
            driver_id = int(path[len("/api/admin/drivers/"):].strip("/"))
            conn.execute("DELETE FROM drivers WHERE id = ?", (driver_id,))
            conn.commit()
            self._send_json(200, {"deleted": True})
            return

        self._send_json(404, {"error": "Endpoint not found"})


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    init_db()
    server = ThreadingHTTPServer((host, port), VoyageHandler)
    print(f"Surendra Car Travels server running at http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    run_server(host, port)
