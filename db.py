"""Database schema, connection management (SQLite locally, Neon PostgreSQL in production), and initial data seeding."""

import json
import os
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

from auth import hash_password

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "car_booking.db")


def get_database_url() -> str:
    return os.environ.get("DATABASE_URL", "").strip()


def is_postgres() -> bool:
    return bool(get_database_url())


def _translate_sql_to_postgres(sql: str) -> str:
    """Convert SQLite '?' placeholders to PostgreSQL '%s' outside single-quoted string literals."""
    out: List[str] = []
    in_quote = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            if in_quote and i + 1 < n and sql[i + 1] == "'":
                out.append("''")
                i += 2
                continue
            in_quote = not in_quote
            out.append(ch)
        elif ch == "?" and not in_quote:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class PostgresCursorWrapper:
    """Thin wrapper around a psycopg cursor supporting index and key access."""

    def __init__(self, cur: Any) -> None:
        self._cur = cur

    def fetchone(self) -> Any:
        row = self._cur.fetchone()
        if row is None:
            return None
        return _PostgresRow(row)

    def fetchall(self) -> List[Any]:
        return [_PostgresRow(r) for r in self._cur.fetchall()]

    @property
    def lastrowid(self) -> Optional[int]:
        return None


class _PostgresRow(dict):
    """Dict subclass that also supports integer positional indexing like sqlite3.Row."""

    def __init__(self, mapping: Dict[str, Any]) -> None:
        super().__init__(mapping)
        self._values = list(mapping.values())

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class PostgresConnectionWrapper:
    """Adapter exposing sqlite3.Connection-compatible methods over a psycopg connection."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def execute(self, sql: str, params: Sequence[Any] = ()) -> PostgresCursorWrapper:
        pg_sql = _translate_sql_to_postgres(sql)
        cur = self._conn.cursor()
        cur.execute(pg_sql, tuple(params) if params else None)
        return PostgresCursorWrapper(cur)

    def executemany(self, sql: str, seq_of_params: Sequence[Sequence[Any]]) -> None:
        pg_sql = _translate_sql_to_postgres(sql)
        with self._conn.cursor() as cur:
            cur.executemany(pg_sql, [tuple(p) for p in seq_of_params])

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def get_connection() -> Any:
    db_url = get_database_url()
    if db_url:
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(db_url, row_factory=dict_row, connect_timeout=5)
        return PostgresConnectionWrapper(conn)

    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def insert_returning_id(conn: Any, sql: str, params: Sequence[Any] = ()) -> int:
    """Execute an INSERT statement and return the newly generated primary key id."""
    if isinstance(conn, PostgresConnectionWrapper):
        pg_sql = sql.rstrip().rstrip(";")
        if "RETURNING" not in pg_sql.upper():
            pg_sql = f"{pg_sql} RETURNING id"
        row = conn.execute(pg_sql, params).fetchone()
        return int(row["id"])
    cur = conn.execute(sql, params)
    return int(cur.lastrowid)


SCHEMA_STATEMENTS: List[str] = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        phone TEXT NOT NULL DEFAULT '',
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'admin' CHECK(role IN ('customer', 'admin')),
        address TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS password_resets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        email TEXT NOT NULL,
        otp_code TEXT NOT NULL,
        token TEXT NOT NULL UNIQUE,
        expires_at TEXT NOT NULL,
        used INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS cars (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        model TEXT NOT NULL,
        seating_capacity INTEGER NOT NULL,
        transmission TEXT NOT NULL DEFAULT 'Automatic',
        fuel_type TEXT NOT NULL DEFAULT 'Petrol',
        ac INTEGER NOT NULL DEFAULT 1,
        base_fare REAL NOT NULL DEFAULT 0,
        per_km_rate REAL NOT NULL,
        daily_rate REAL NOT NULL,
        registration_number TEXT NOT NULL,
        image_url TEXT NOT NULL,
        features_json TEXT NOT NULL DEFAULT '[]',
        is_available INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tour_packages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        starting_location TEXT NOT NULL,
        destination TEXT NOT NULL,
        duration TEXT NOT NULL,
        distance_km REAL NOT NULL DEFAULT 0,
        car_type TEXT NOT NULL,
        car_id INTEGER,
        price REAL NOT NULL,
        description TEXT NOT NULL,
        highlights_json TEXT NOT NULL DEFAULT '[]',
        image_url TEXT NOT NULL,
        is_popular INTEGER NOT NULL DEFAULT 0,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        FOREIGN KEY (car_id) REFERENCES cars(id) ON DELETE SET NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS drivers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        phone TEXT NOT NULL,
        whatsapp_number TEXT NOT NULL,
        license_number TEXT NOT NULL,
        experience_years INTEGER NOT NULL DEFAULT 5,
        rating REAL NOT NULL DEFAULT 4.9,
        car_model TEXT NOT NULL,
        car_registration_number TEXT NOT NULL,
        car_id INTEGER,
        profile_image TEXT NOT NULL DEFAULT '',
        is_available INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        FOREIGN KEY (car_id) REFERENCES cars(id) ON DELETE SET NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        booking_id TEXT NOT NULL UNIQUE,
        user_id INTEGER,
        tour_package_id INTEGER,
        trip_type TEXT NOT NULL,
        pickup_location TEXT NOT NULL,
        destination TEXT NOT NULL,
        pickup_date TEXT NOT NULL,
        pickup_time TEXT NOT NULL,
        return_date TEXT DEFAULT '',
        distance_km REAL NOT NULL DEFAULT 50,
        passengers INTEGER NOT NULL DEFAULT 1,
        car_type TEXT NOT NULL,
        car_id INTEGER,
        customer_name TEXT NOT NULL,
        customer_phone TEXT NOT NULL,
        customer_email TEXT NOT NULL DEFAULT '',
        additional_requirements TEXT DEFAULT '',
        base_amount REAL NOT NULL DEFAULT 0,
        distance_amount REAL NOT NULL DEFAULT 0,
        extra_charges REAL NOT NULL DEFAULT 0,
        discount_amount REAL NOT NULL DEFAULT 0,
        tax_amount REAL NOT NULL DEFAULT 0,
        estimated_price REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending', 'Confirmed', 'Completed', 'Cancelled')),
        driver_id INTEGER,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
        FOREIGN KEY (tour_package_id) REFERENCES tour_packages(id) ON DELETE SET NULL,
        FOREIGN KEY (car_id) REFERENCES cars(id) ON DELETE SET NULL,
        FOREIGN KEY (driver_id) REFERENCES drivers(id) ON DELETE SET NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS pricing_config (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT NOT NULL UNIQUE,
        label TEXT NOT NULL,
        value TEXT NOT NULL,
        unit TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT NOT NULL,
        location TEXT NOT NULL,
        rating REAL NOT NULL DEFAULT 5.0,
        comment TEXT NOT NULL,
        trip_name TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS contact_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL,
        phone TEXT NOT NULL DEFAULT '',
        subject TEXT NOT NULL,
        message TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'New' CHECK(status IN ('New', 'Read', 'Replied')),
        admin_reply TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS notifications_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        booking_id TEXT DEFAULT '',
        channel TEXT NOT NULL CHECK(channel IN ('email', 'whatsapp')),
        recipient_type TEXT NOT NULL CHECK(recipient_type IN ('customer', 'admin')),
        recipient TEXT NOT NULL,
        subject TEXT NOT NULL DEFAULT '',
        body TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'simulated',
        provider TEXT NOT NULL DEFAULT '',
        external_link TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
]


def _ddl_for_postgres(stmt: str) -> str:
    return (
        stmt.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        .replace(" REAL ", " DOUBLE PRECISION ")
    )


def init_db() -> None:
    conn = get_connection()
    pg = isinstance(conn, PostgresConnectionWrapper)
    try:
        for stmt in SCHEMA_STATEMENTS:
            ddl = _ddl_for_postgres(stmt) if pg else stmt
            conn.execute(ddl)
        conn.commit()
        seed_initial_data(conn)
    finally:
        conn.close()


def seed_reference_data(conn: Any) -> Dict[str, int]:
    """Idempotently seed only reference tables (pricing_config, cars, tour_packages, drivers)."""
    now = datetime.now().isoformat(timespec="seconds")
    inserted: Dict[str, int] = {"pricing_config": 0, "cars": 0, "tour_packages": 0, "drivers": 0}

    if conn.execute("SELECT COUNT(*) FROM pricing_config").fetchone()[0] == 0:
        configs = [
            ("tax_percent", "GST / Tax Percentage", "0", "%", "Optional tax percentage on trip fare"),
            ("min_km_per_day", "Minimum KM / Day", "250", "km", "Minimum billable kilometers charged per day"),
            ("driver_allowance_per_day", "Driver Fare (Bata) / Day", "300", "INR", "₹300/day driver fare per booking (Tollgates & Parking excluded)"),
            ("night_charge", "Night Pickup Surcharge", "0", "INR", "Optional surcharge for 10 PM - 5 AM pickups"),
            ("round_trip_discount_percent", "Round-Trip Discount", "0", "%", "Optional round-trip discount"),
            ("airport_parking_fee", "Airport Toll & Parking", "0", "INR", "Optional airport parking fee"),
            ("currency_symbol", "Currency Symbol", "₹", "", "Display currency symbol"),
            ("company_name", "Company Name", "Surendra Car Travels", "", "Brand name used across website & notifications"),
            ("company_phone", "Support Phone", "+91 93903 66266", "", "Customer helpline phone number"),
            ("company_whatsapp", "Owner WhatsApp Number", "+919390366266", "", "WhatsApp number for admin notifications & customer chat"),
            ("company_email", "Admin Notification Email", "surendra7997462@gmail.com", "", "Receives new booking alerts & contact messages"),
            ("company_address", "Pickup Zone & Service Coverage", "Pickup: Rajahmundry & Nearby Areas • Drops All Over India", "", "Shown in footer & Contact Us page"),
        ]
        conn.executemany(
            "INSERT INTO pricing_config (key, label, value, unit, description, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            [(k, l, v, u, d, now) for k, l, v, u, d in configs],
        )
        inserted["pricing_config"] = len(configs)

    if conn.execute("SELECT COUNT(*) FROM cars").fetchone()[0] == 0:
        cars = [
            (
                "Maruti Swift Dzire (White)",
                "Sedan",
                "Maruti Suzuki Dzire VXi — White",
                4,
                "Manual / AMT",
                "Petrol / CNG",
                1,
                0,
                16,
                2200,
                "AP-05-ST-1515",
                "/static/images/car-dzire-white.jpg",
                json.dumps(["Pearl White Finish", "₹16 / km Exact Rate", "Comfortable 4-Seater", "AC Cabin", "All-India Permit"]),
                1,
                now,
            ),
            (
                "Maruti Ertiga (White)",
                "MUV",
                "Maruti Suzuki Ertiga ZXi — White",
                7,
                "Manual / Automatic",
                "Petrol / CNG",
                1,
                0,
                18,
                2800,
                "AP-05-ST-1717",
                "/static/images/car-ertiga-white.jpg",
                json.dumps(["Pearl White Finish", "₹18 / km Exact Rate", "7-Seater Family MPV", "Roof Rear AC", "All-India Permit"]),
                1,
                now,
            ),
            (
                "Kia Carens (White)",
                "Premium MPV",
                "Kia Carens Prestige — White",
                7,
                "Automatic",
                "Diesel / Petrol",
                1,
                0,
                22,
                3400,
                "AP-05-ST-2020",
                "/static/images/car-carens-white.jpg",
                json.dumps(["Glacier White Finish", "₹22 / km Exact Rate", "Plush 3-Row Cabin", "USB-C Every Row", "All-India Permit"]),
                1,
                now,
            ),
            (
                "Toyota Innova Crysta (White)",
                "SUV",
                "Toyota Innova Crysta — White",
                7,
                "Automatic",
                "Diesel",
                1,
                0,
                24,
                4200,
                "AP-05-ST-2424",
                "/static/images/car-innova-white.jpg",
                json.dumps(["Super White Finish", "₹24 / km Exact Rate", "Captain Lounge Seats", "5 Suitcases", "All-India Permit"]),
                1,
                now,
            ),
            (
                "Mahindra Thar 4x4 (Black)",
                "Adventure SUV",
                "Mahindra Thar LX Hardtop — Black",
                4,
                "Automatic",
                "Diesel 4x4",
                1,
                0,
                22,
                4000,
                "AP-05-ST-4444",
                "/static/images/car-thar-black.jpg",
                json.dumps(["Jet Black 4x4 Hardtop", "₹22 / km Exact Rate", "Hill & Off-Road Ready", "Touchscreen Audio", "All-India Permit"]),
                1,
                now,
            ),
        ]
        conn.executemany(
            """INSERT INTO cars (name, category, model, seating_capacity, transmission, fuel_type, ac,
               base_fare, per_km_rate, daily_rate, registration_number, image_url, features_json, is_available, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            cars,
        )
        inserted["cars"] = len(cars)

    if conn.execute("SELECT COUNT(*) FROM tour_packages").fetchone()[0] == 0:
        car_id_by_name = {
            r["name"]: r["id"]
            for r in conn.execute("SELECT id, name FROM cars").fetchall()
        }
        tours = [
            (
                "Rajahmundry & Konaseema Local City Tour",
                "Local City Tour",
                "Rajahmundry City Center (Main Road)",
                "Konaseema & Amalapuram",
                "1 Day / 65 km",
                65,
                "Sedan",
                car_id_by_name.get("Maruti Swift Dzire (White)"),
                975,
                "Explore Godavari Bridge, Dowleswaram Barrage, Kadiyam nurseries, and lush Konaseema canals starting from Rajahmundry in a White Swift Dzire (65 km × ₹15/km).",
                json.dumps(["Pickup in Rajahmundry", "White Swift Dzire ₹15/km", "Exact map km pricing", "Godavari & Kadiyam stops"]),
                "/static/images/tour-city.jpg",
                1,
                1,
                now,
            ),
            (
                "Maredumilli Forest & Waterfalls One-Day Trip",
                "One-Day Trip",
                "Rajahmundry City Center (Main Road)",
                "Maredumilli Forest & Waterfalls",
                "1 Day / 88 km",
                88,
                "Adventure SUV",
                car_id_by_name.get("Mahindra Thar 4x4 (Black)"),
                1936,
                "Scenic Eastern Ghats forest drive from Rajahmundry to Amruthadhara & Jalatarangini waterfalls in a Black Mahindra Thar (88 km × ₹22/km).",
                json.dumps(["Pickup near Rajahmundry", "Black Thar 4x4 ₹22/km", "Waterfalls & bamboo chicken", "Exact map distance fare"]),
                "/static/images/dest-manali.jpg",
                1,
                1,
                now,
            ),
            (
                "Annavaram & Kakinada Coastal Family Tour",
                "Family Tour",
                "Rajahmundry Railway Station",
                "Annavaram Satyanarayana Swamy Temple",
                "1 Day / 84 km",
                84,
                "MUV",
                car_id_by_name.get("Maruti Ertiga (White)"),
                1428,
                "Comfortable family darshan & coastal trip from Rajahmundry to Annavaram Temple & Kakinada Beach in a White Maruti Ertiga (84 km × ₹17/km).",
                json.dumps(["7-Seater White Ertiga", "₹17/km exact map fare", "Doorstep Rajahmundry pickup", "Senior-friendly comfort"]),
                "/static/images/tour-temple.jpg",
                1,
                1,
                now,
            ),
            (
                "Tirupati Balaji Sacred Temple Tour",
                "Temple Tour",
                "Rajahmundry City Center (Main Road)",
                "Tirupati (Tirumala Balaji)",
                "2 Days / 565 km",
                565,
                "Premium MPV",
                car_id_by_name.get("Kia Carens (White)"),
                11300,
                "Direct pilgrimage journey from Rajahmundry to Tirupati & Tirumala in a spacious White Kia Carens (565 km × ₹20/km).",
                json.dumps(["White Kia Carens ₹20/km", "Pickup near Rajahmundry", "Direct highway cruise", "24/7 WhatsApp support"]),
                "/static/images/tour-temple.jpg",
                1,
                1,
                now,
            ),
            (
                "Rajahmundry Airport (RJA) Express Pickup & Drop",
                "Airport Pickup & Drop",
                "Rajahmundry Airport (Madhurapudi - RJA)",
                "Rajahmundry City Center (Main Road)",
                "Transfer / 18 km",
                18,
                "Sedan",
                car_id_by_name.get("Maruti Swift Dzire (White)"),
                270,
                "Punctual flight-tracked pickup from Rajahmundry Airport (Madhurapudi) to anywhere in Rajahmundry or nearby towns (18 km × ₹15/km).",
                json.dumps(["Madhurapudi Airport RJA", "White Swift Dzire ₹15/km", "Exact map km fare", "24/7 flight tracking"]),
                "/static/images/car-dzire-white.jpg",
                1,
                1,
                now,
            ),
            (
                "Visakhapatnam & Araku Valley Weekend Package",
                "Weekend Tour Packages",
                "Rajahmundry City Center (Main Road)",
                "Araku Valley",
                "2 Days / 295 km",
                295,
                "SUV",
                car_id_by_name.get("Toyota Innova Crysta (White)"),
                7080,
                "Relaxing mountain & coastal getaway from Rajahmundry to Vizag & Araku coffee valleys in a White Toyota Innova Crysta (295 km × ₹24/km).",
                json.dumps(["White Innova Crysta ₹24/km", "Rajahmundry pickup", "Araku & Borra Caves", "All-India tourist permit"]),
                "/static/images/dest-kerala.jpg",
                1,
                1,
                now,
            ),
            (
                "Hyderabad / Vijayawada / All-India Outstation Trip",
                "Outstation Trips",
                "Rajahmundry Railway Station",
                "Hyderabad",
                "Outstation / 415 km",
                415,
                "MUV",
                car_id_by_name.get("Maruti Ertiga (White)"),
                7055,
                "Direct Rajahmundry pickup to Hyderabad, Vijayawada, Bengaluru, Chennai, Goa, Agra, or anywhere across India at exact map km rates (415 km × ₹17/km).",
                json.dumps(["Pickup near Rajahmundry", "Drop All Over India", "White Ertiga ₹17/km", "Instant Email & WA alert"]),
                "/static/images/dest-taj.jpg",
                1,
                1,
                now,
            ),
        ]
        conn.executemany(
            """INSERT INTO tour_packages (name, category, starting_location, destination, duration, distance_km,
               car_type, car_id, price, description, highlights_json, image_url, is_popular, is_active, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            tours,
        )
        inserted["tour_packages"] = len(tours)

    if conn.execute("SELECT COUNT(*) FROM drivers").fetchone()[0] == 0:
        car_id_by_name = {
            r["name"]: r["id"]
            for r in conn.execute("SELECT id, name FROM cars").fetchall()
        }
        drivers = [
            ("Surendra Reddy", "+919390366266", "+919390366266", "AP05-2015-004120", 10, 4.96, "Toyota Innova Crysta (White)", "AP-05-ST-2424", car_id_by_name.get("Toyota Innova Crysta (White)"), "", 1, now),
            ("Rajesh Kumar", "+919840551122", "+919840551122", "AP05-2016-004821", 9, 4.92, "Maruti Swift Dzire (White)", "AP-05-ST-1515", car_id_by_name.get("Maruti Swift Dzire (White)"), "", 1, now),
            ("Suresh Babu", "+919840553344", "+919840553344", "AP05-2014-009310", 12, 4.94, "Maruti Ertiga (White)", "AP-05-ST-1717", car_id_by_name.get("Maruti Ertiga (White)"), "", 1, now),
            ("Vikram Rathore", "+919840557788", "+919840557788", "AP05-2017-002190", 8, 4.90, "Kia Carens (White)", "AP-05-ST-2020", car_id_by_name.get("Kia Carens (White)"), "", 1, now),
            ("Karthik Varma", "+919840559900", "+919840559900", "AP05-2018-006543", 7, 4.88, "Mahindra Thar 4x4 (Black)", "AP-05-ST-4444", car_id_by_name.get("Mahindra Thar 4x4 (Black)"), "", 1, now),
        ]
        conn.executemany(
            """INSERT INTO drivers (name, phone, whatsapp_number, license_number, experience_years, rating,
               car_model, car_registration_number, car_id, profile_image, is_available, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            drivers,
        )
        inserted["drivers"] = len(drivers)

    return inserted


def seed_initial_data(conn: Any) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    today = datetime.now().strftime("%Y-%m-%d")
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    last_week = (datetime.now() - timedelta(days=6)).strftime("%Y-%m-%d")

    seed_reference_data(conn)

    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        is_prod = bool(os.environ.get("VERCEL") or get_database_url())
        admin_pw = os.environ.get("ADMIN_INITIAL_PASSWORD", "").strip()
        if not admin_pw and not is_prod:
            admin_pw = "Admin@123"
        if admin_pw:
            conn.execute(
                "INSERT INTO users (name, email, phone, password_hash, role, address, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("Surendra Admin", "surendra7997462@gmail.com", "+919390366266", hash_password(admin_pw), "admin", "Rajahmundry, Andhra Pradesh", now),
            )

    if conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 0:
        sample_bookings = [
            (
                "VD-20261130-1001", None, None, "Round-Trip", "Rajahmundry City Center (Main Road)", "Araku Valley",
                tomorrow, "06:00", "", 295.0, 5, "SUV", 4,
                "Arjun Mehta", "+919840112233", "", "",
                0, 14160.0, 300.0, 0, 0, 14460.0, "Confirmed", 1, now, now
            ),
            (
                "VD-20261130-1002", None, None, "Round-Trip", "Rajahmundry Airport (Madhurapudi - RJA)", "Danavaipeta, Rajahmundry",
                today, "18:45", "", 18.0, 3, "Sedan", 1,
                "Arjun Mehta", "+919840112233", "", "",
                0, 4000.0, 300.0, 0, 0, 4300.0, "Pending", None, now, now
            ),
            (
                "VD-20261124-0944", None, None, "Round-Trip", "Rajahmundry Railway Station", "Annavaram Satyanarayana Swamy Temple",
                last_week, "05:30", "", 84.0, 6, "MUV", 2,
                "Priya Nair", "+919845667788", "", "",
                0, 4500.0, 300.0, 0, 0, 4800.0, "Completed", 3, now, now
            ),
        ]
        conn.executemany(
            """INSERT INTO bookings (booking_id, user_id, tour_package_id, trip_type, pickup_location, destination,
               pickup_date, pickup_time, return_date, distance_km, passengers, car_type, car_id,
               customer_name, customer_phone, customer_email, additional_requirements,
               base_amount, distance_amount, extra_charges, discount_amount, tax_amount, estimated_price,
               status, driver_id, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            sample_bookings,
        )

    if conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 0:
        reviews = [
            ("Ananya Sharma", "Rajahmundry", 5.0, "Booked the White Innova Crysta at ₹24/km from Rajahmundry to Araku Valley. Exact map kilometer fare with zero hidden charges!", "Araku Valley Round-Trip", now),
            ("Karthik Rao", "Kovvur", 4.9, "Picked Rajahmundry Airport on the map, saw the exact ₹16/km Dzire fare immediately, and booked in 30 seconds without login.", "Rajahmundry Airport Round-Trip", now),
            ("Meera Sundaram", "Kadiyam", 5.0, "Booked White Kia Carens (₹22/km) for our Tirupati trip from Rajahmundry. Smooth booking & instant WhatsApp confirmation.", "Tirupati Round-Trip", now),
            ("Rohan Deshmukh", "Rajahmundry", 4.9, "Rented the White Ertiga (₹18/km) for Maredumilli waterfalls! Clean car and great support on 9390366266.", "Maredumilli Round-Trip", now),
        ]
        conn.executemany(
            "INSERT INTO reviews (customer_name, location, rating, comment, trip_name, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            reviews,
        )

    if conn.execute("SELECT COUNT(*) FROM contact_messages").fetchone()[0] == 0:
        conn.execute(
            "INSERT INTO contact_messages (name, email, phone, subject, message, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("Deepak Verma", "deepak.v@example.com", "+919811223344", "Rajahmundry to Hyderabad Group Trip", "Looking for White Ertiga & Innova Crysta from Rajahmundry Railway Station to Hyderabad.", "New", now),
        )

    conn.commit()


def get_pricing_config_map(conn: Any) -> Dict[str, str]:
    rows = conn.execute("SELECT key, value FROM pricing_config").fetchall()
    return {r["key"]: r["value"] for r in rows}


def row_to_dict(row: Any) -> Dict[str, Any]:
    return dict(row) if row is not None else {}


def rows_to_list(rows: Sequence[Any]) -> List[Dict[str, Any]]:
    return [dict(r) for r in rows]
