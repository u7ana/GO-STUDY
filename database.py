import sqlite3
import os
import hashlib
import secrets
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(__file__), "gostudy.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    # --- Auth table (decoupled from user profile) ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS auth (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            failed_attempts INTEGER DEFAULT 0,
            locked_until TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    # --- Users profile table ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            auth_id INTEGER UNIQUE NOT NULL REFERENCES auth(id),
            name TEXT NOT NULL,
            role TEXT DEFAULT 'student',  -- student | manager | admin
            points INTEGER DEFAULT 0,
            avatar_initials TEXT,
            membership TEXT DEFAULT 'Bronze',
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    # --- Venues ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS venues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            type TEXT NOT NULL,        -- cafe | library | workspace
            address TEXT NOT NULL,
            distance_km REAL DEFAULT 0,
            price_per_hour REAL DEFAULT 0,
            wifi INTEGER DEFAULT 1,
            power_outlets INTEGER DEFAULT 0,
            quiet_zone INTEGER DEFAULT 0,
            printing INTEGER DEFAULT 0,
            coffee INTEGER DEFAULT 0,
            total_seats INTEGER DEFAULT 20,
            available_seats INTEGER DEFAULT 20,
            operating_hours TEXT DEFAULT '08:00-22:00',
            description TEXT,
            image_url TEXT,
            manager_id INTEGER REFERENCES users(id),
            active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    # --- Reviews ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            venue_id INTEGER NOT NULL REFERENCES venues(id),
            user_id INTEGER NOT NULL REFERENCES users(id),
            rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
            comment TEXT,
            manager_reply TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    # --- Reservations ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            venue_id INTEGER NOT NULL REFERENCES venues(id),
            date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            seat_type TEXT DEFAULT 'desk',  -- desk | table | private_room
            status TEXT DEFAULT 'confirmed', -- confirmed | cancelled | completed | no_show
            points_awarded INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(venue_id, date, start_time, seat_type)  -- prevents double-booking same slot
        )
    """)

    # --- Points ledger ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS points_ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            delta INTEGER NOT NULL,       -- positive = earned, negative = spent
            reason TEXT NOT NULL,
            reservation_id INTEGER REFERENCES reservations(id),
            coupon_id INTEGER,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    # --- Coupons ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS coupons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            user_id INTEGER NOT NULL REFERENCES users(id),
            discount_percent REAL DEFAULT 10,
            points_cost INTEGER NOT NULL,
            status TEXT DEFAULT 'active',  -- active | used | expired
            qr_data TEXT,
            expires_at TEXT,
            used_at TEXT,
            venue_id INTEGER REFERENCES venues(id),
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    # --- Sessions ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            expires_at TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    # Indexes
    c.execute("CREATE INDEX IF NOT EXISTS idx_auth_email ON auth(email)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_reservations_user ON reservations(user_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_reservations_venue_date ON reservations(venue_id, date)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_reviews_venue ON reviews(venue_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_coupons_user ON coupons(user_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_sessions_token ON sessions(token)")

    conn.commit()
    conn.close()


def seed_db():
    """Pre-populate with realistic Alexandria study spots."""
    conn = get_db()
    c = conn.cursor()

    # Check if already seeded
    existing = c.execute("SELECT COUNT(*) FROM venues").fetchone()[0]
    if existing > 0:
        conn.close()
        return

    venues = [
        {
            "name": "The Study Lounge",
            "type": "cafe",
            "address": "15 Fouad St, Raml Station, Alexandria",
            "distance_km": 0.3,
            "price_per_hour": 25,
            "wifi": 1, "power_outlets": 1, "quiet_zone": 1, "printing": 0, "coffee": 1,
            "total_seats": 30, "available_seats": 12,
            "operating_hours": "08:00-23:00",
            "description": "A cozy cafe with dedicated study desks, fast Wi-Fi, and great espresso. Perfect for long study sessions with plenty of natural light.",
            "image_url": "/static/img/venue1.jpg",
        },
        {
            "name": "Central Library Hub",
            "type": "library",
            "address": "Chatby Campus, Alexandria University, Alexandria",
            "distance_km": 0.5,
            "price_per_hour": 0,
            "wifi": 1, "power_outlets": 1, "quiet_zone": 1, "printing": 1, "coffee": 0,
            "total_seats": 50, "available_seats": 28,
            "operating_hours": "09:00-21:00",
            "description": "The main academic library hub with silent study zones, group rooms, and printing facilities. Free for all students.",
            "image_url": "/static/img/venue2.jpg",
        },
        {
            "name": "Brew & Books",
            "type": "cafe",
            "address": "42 Saad Zaghloul Square, Alexandria",
            "distance_km": 0.8,
            "price_per_hour": 30,
            "wifi": 1, "power_outlets": 1, "quiet_zone": 0, "printing": 0, "coffee": 1,
            "total_seats": 20, "available_seats": 8,
            "operating_hours": "07:00-00:00",
            "description": "A vibrant bookshop-cafe hybrid. Great coffee, ambient music, and a curated selection of academic books. Ideal for creative study sessions.",
            "image_url": "/static/img/venue3.jpg",
        },
        {
            "name": "Mindspace Workspace",
            "type": "workspace",
            "address": "88 El-Horreya Rd, Gleem, Alexandria",
            "distance_km": 1.2,
            "price_per_hour": 40,
            "wifi": 1, "power_outlets": 1, "quiet_zone": 1, "printing": 1, "coffee": 1,
            "total_seats": 40, "available_seats": 22,
            "operating_hours": "06:00-23:00",
            "description": "A professional co-working space with private pods, high-speed fiber Wi-Fi, and standing desks. Perfect for focused deep-work sessions.",
            "image_url": "/static/img/venue4.jpg",
        },
    ]

    for v in venues:
        c.execute("""
            INSERT INTO venues (name, type, address, distance_km, price_per_hour, wifi, power_outlets,
                quiet_zone, printing, coffee, total_seats, available_seats, operating_hours, description, image_url)
            VALUES (:name, :type, :address, :distance_km, :price_per_hour, :wifi, :power_outlets,
                :quiet_zone, :printing, :coffee, :total_seats, :available_seats, :operating_hours, :description, :image_url)
        """, v)

    # Seed an admin account
    pw_hash = hashlib.sha256("Admin@123".encode()).hexdigest()
    c.execute("INSERT OR IGNORE INTO auth (email, password_hash) VALUES (?, ?)", ("admin@gostudy.app", pw_hash))
    auth_id = c.execute("SELECT id FROM auth WHERE email='admin@gostudy.app'").fetchone()["id"]
    c.execute("""
        INSERT OR IGNORE INTO users (auth_id, name, role, points, avatar_initials, membership)
        VALUES (?, ?, 'admin', 0, 'AD', 'Gold')
    """, (auth_id, "Admin"))

    # Seed a demo student
    pw_hash2 = hashlib.sha256("Student@123".encode()).hexdigest()
    c.execute("INSERT OR IGNORE INTO auth (email, password_hash) VALUES (?, ?)", ("emily@university.edu", pw_hash2))
    auth_id2 = c.execute("SELECT id FROM auth WHERE email='emily@university.edu'").fetchone()["id"]
    c.execute("""
        INSERT OR IGNORE INTO users (auth_id, name, role, points, avatar_initials, membership)
        VALUES (?, ?, 'student', 275, 'ES', 'Gold')
    """, (auth_id2, "Emily Smith"))

    # Seed some reviews
    emily_id = c.execute("SELECT id FROM users WHERE auth_id=?", (auth_id2,)).fetchone()["id"]
    reviews_data = [
        (1, emily_id, 5, "Amazing place! Fast Wi-Fi and great coffee. Definitely coming back."),
        (2, emily_id, 5, "Super quiet and well-organized. The printing service is a lifesaver."),
        (3, emily_id, 4, "Love the vibe here. The coffee is excellent. Gets a bit noisy on weekends."),
        (4, emily_id, 5, "Top-notch workspace. The private pods are worth every penny."),
    ]
    for r in reviews_data:
        c.execute("""
            INSERT OR IGNORE INTO reviews (venue_id, user_id, rating, comment)
            VALUES (?, ?, ?, ?)
        """, r)

    # Seed some reservations for demo
    past_dates = [
        (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(1, 4)
    ]
    reservation_seeds = [
        (emily_id, 1, past_dates[0], "14:00", "16:00", "desk", "completed", 25),
        (emily_id, 2, past_dates[1], "10:00", "12:00", "table", "completed", 25),
        (emily_id, 3, past_dates[2], "15:00", "17:00", "desk", "completed", 25),
    ]
    for rs in reservation_seeds:
        c.execute("""
            INSERT OR IGNORE INTO reservations (user_id, venue_id, date, start_time, end_time, seat_type, status, points_awarded)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, rs)
        c.execute("""
            INSERT INTO points_ledger (user_id, delta, reason)
            VALUES (?, 25, 'Booking completed')
        """, (emily_id,))

    conn.commit()
    conn.close()
    print("Database seeded successfully.")


# ── Helper: hash password ──────────────────────────────────────────────────────
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


# ── Helper: create session token ───────────────────────────────────────────────
def create_session(user_id: int) -> str:
    token = secrets.token_hex(32)
    expires = (datetime.now() + timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
        (token, user_id, expires)
    )
    conn.commit()
    conn.close()
    return token


# ── Helper: validate session ───────────────────────────────────────────────────
def get_session_user(token: str):
    if not token:
        return None
    conn = get_db()
    row = conn.execute("""
        SELECT u.*, a.email
        FROM sessions s
        JOIN users u ON s.user_id = u.id
        JOIN auth a ON u.auth_id = a.id
        WHERE s.token = ? AND s.expires_at > datetime('now')
    """, (token,)).fetchone()
    conn.close()
    return dict(row) if row else None


# ── Helper: get venue average rating ──────────────────────────────────────────
def venue_avg_rating(venue_id: int, conn) -> float:
    row = conn.execute(
        "SELECT AVG(rating) as avg FROM reviews WHERE venue_id=?", (venue_id,)
    ).fetchone()
    return round(row["avg"] or 0, 1)


if __name__ == "__main__":
    init_db()
    seed_db()
    print("DB initialized at", DB_PATH)
