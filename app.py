import csv
import io
import json
import secrets
import sqlite3
from datetime import datetime, timedelta
from functools import wraps

from flask import (Flask, Response, g, jsonify, redirect, render_template,
                   request, send_from_directory, session, url_for)

import database as db

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

# Auto-initialize DB on startup (works for both gunicorn and direct run)
db.init_db()
db.seed_db()


# ── DB per-request ─────────────────────────────────────────────────────────────
def get_conn():
    if "conn" not in g:
        g.conn = db.get_db()
    return g.conn


@app.teardown_appcontext
def close_conn(e=None):
    conn = g.pop("conn", None)
    if conn:
        conn.close()


# ── Auth helpers ───────────────────────────────────────────────────────────────
def current_user():
    token = request.cookies.get("session_token")
    return db.get_session_user(token)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "Unauthorized"}), 401
        return f(*args, **kwargs)
    return decorated


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            user = current_user()
            if not user or user["role"] not in roles:
                return jsonify({"error": "Forbidden"}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator


# ── Page routes (SPA shell) ────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


# ── API: Auth ──────────────────────────────────────────────────────────────────
@app.route("/api/auth/register", methods=["POST"])
def register():
    data = request.json
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not name or not email or not password:
        return jsonify({"error": "All fields required"}), 400
    if len(password) < 8 or not any(c.isdigit() for c in password):
        return jsonify({"error": "Password must be ≥8 chars and include a number"}), 400

    conn = get_conn()
    try:
        pw_hash = db.hash_password(password)
        conn.execute("INSERT INTO auth (email, password_hash) VALUES (?, ?)", (email, pw_hash))
        auth_id = conn.execute("SELECT id FROM auth WHERE email=?", (email,)).fetchone()["id"]
        initials = "".join(p[0].upper() for p in name.split()[:2])
        conn.execute(
            "INSERT INTO users (auth_id, name, avatar_initials) VALUES (?, ?, ?)",
            (auth_id, name, initials)
        )
        conn.commit()
        user = conn.execute("SELECT * FROM users WHERE auth_id=?", (auth_id,)).fetchone()
        token = db.create_session(user["id"])
        resp = jsonify({"user": dict(user), "email": email})
        resp.set_cookie("session_token", token, httponly=True, max_age=86400)
        return resp
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email already registered"}), 409


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.json
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    conn = get_conn()
    auth = conn.execute("SELECT * FROM auth WHERE email=?", (email,)).fetchone()
    if not auth:
        return jsonify({"error": "Invalid credentials"}), 401

    # Brute-force protection
    if auth["locked_until"]:
        locked_until = datetime.strptime(auth["locked_until"], "%Y-%m-%d %H:%M:%S")
        if datetime.now() < locked_until:
            remaining = int((locked_until - datetime.now()).total_seconds() / 60) + 1
            return jsonify({"error": f"Account locked. Try again in {remaining} minute(s)."}), 429

    pw_hash = db.hash_password(password)
    if auth["password_hash"] != pw_hash:
        attempts = auth["failed_attempts"] + 1
        if attempts >= 3:
            locked = (datetime.now() + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute("UPDATE auth SET failed_attempts=?, locked_until=? WHERE id=?",
                         (attempts, locked, auth["id"]))
        else:
            conn.execute("UPDATE auth SET failed_attempts=? WHERE id=?", (attempts, auth["id"]))
        conn.commit()
        return jsonify({"error": "Invalid credentials"}), 401

    # Success — reset lock
    conn.execute("UPDATE auth SET failed_attempts=0, locked_until=NULL WHERE id=?", (auth["id"],))
    conn.commit()

    user = conn.execute("SELECT * FROM users WHERE auth_id=?", (auth["id"],)).fetchone()
    token = db.create_session(user["id"])
    resp = jsonify({"user": dict(user), "email": email})
    resp.set_cookie("session_token", token, httponly=True, max_age=86400)
    return resp


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    token = request.cookies.get("session_token")
    if token:
        conn = get_conn()
        conn.execute("DELETE FROM sessions WHERE token=?", (token,))
        conn.commit()
    resp = jsonify({"ok": True})
    resp.delete_cookie("session_token")
    return resp


@app.route("/api/auth/me")
def me():
    user = current_user()
    if not user:
        return jsonify({"user": None})
    return jsonify({"user": user})


# ── API: User profile ──────────────────────────────────────────────────────────
@app.route("/api/user/profile", methods=["PUT"])
@login_required
def update_profile():
    user = current_user()
    data = request.json
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Name required"}), 400
    initials = "".join(p[0].upper() for p in name.split()[:2])
    conn = get_conn()
    conn.execute("UPDATE users SET name=?, avatar_initials=? WHERE id=?",
                 (name, initials, user["id"]))
    conn.commit()
    return jsonify({"ok": True})


@app.route("/api/user/password", methods=["PUT"])
@login_required
def change_password():
    user = current_user()
    data = request.json
    old_pw = data.get("old_password") or ""
    new_pw = data.get("new_password") or ""

    if len(new_pw) < 8 or not any(c.isdigit() for c in new_pw):
        return jsonify({"error": "Password must be ≥8 chars and include a number"}), 400

    conn = get_conn()
    auth = conn.execute("SELECT * FROM auth WHERE id=?", (user["auth_id"],)).fetchone()
    if auth["password_hash"] != db.hash_password(old_pw):
        return jsonify({"error": "Old password incorrect"}), 401

    conn.execute("UPDATE auth SET password_hash=? WHERE id=?",
                 (db.hash_password(new_pw), user["auth_id"]))
    conn.commit()
    return jsonify({"ok": True})


@app.route("/api/user/favorites")
@login_required
def get_favorites():
    user = current_user()
    conn = get_conn()
    rows = conn.execute("""
        SELECT v.* FROM reservations r
        JOIN venues v ON r.venue_id = v.id
        WHERE r.user_id=? AND r.status='completed'
        GROUP BY v.id ORDER BY COUNT(*) DESC LIMIT 1
    """, (user["id"],)).fetchall()
    return jsonify({"favorites": [dict(r) for r in rows]})


# ── API: Venues ────────────────────────────────────────────────────────────────
@app.route("/api/venues")
def get_venues():
    conn = get_conn()
    q = request.args.get("q", "")
    min_rating = request.args.get("min_rating", 0, type=float)
    max_price = request.args.get("max_price", 9999, type=float)
    max_distance = request.args.get("max_distance", 9999, type=float)
    amenities = request.args.getlist("amenity")

    sql = "SELECT * FROM venues WHERE active=1"
    params = []

    if q:
        sql += " AND (name LIKE ? OR address LIKE ? OR type LIKE ?)"
        params += [f"%{q}%", f"%{q}%", f"%{q}%"]
    if max_price < 9999:
        sql += " AND price_per_hour <= ?"
        params.append(max_price)
    if max_distance < 9999:
        sql += " AND distance_km <= ?"
        params.append(max_distance)

    amenity_map = {"wifi": "wifi", "power": "power_outlets", "quiet": "quiet_zone",
                   "printing": "printing", "coffee": "coffee"}
    for a in amenities:
        if a in amenity_map:
            sql += f" AND {amenity_map[a]}=1"

    sql += " ORDER BY distance_km"
    rows = conn.execute(sql, params).fetchall()

    venues = []
    for r in rows:
        v = dict(r)
        v["avg_rating"] = db.venue_avg_rating(v["id"], conn)
        v["review_count"] = conn.execute(
            "SELECT COUNT(*) FROM reviews WHERE venue_id=?", (v["id"],)
        ).fetchone()[0]
        if min_rating and v["avg_rating"] < min_rating:
            continue
        venues.append(v)

    return jsonify({"venues": venues})


@app.route("/api/venues/<int:venue_id>")
def get_venue(venue_id):
    conn = get_conn()
    row = conn.execute("SELECT * FROM venues WHERE id=? AND active=1", (venue_id,)).fetchone()
    if not row:
        return jsonify({"error": "Not found"}), 404
    v = dict(row)
    v["avg_rating"] = db.venue_avg_rating(venue_id, conn)
    reviews = conn.execute("""
        SELECT r.*, u.name as user_name, u.avatar_initials
        FROM reviews r JOIN users u ON r.user_id=u.id
        WHERE r.venue_id=? ORDER BY r.created_at DESC
    """, (venue_id,)).fetchall()
    v["reviews"] = [dict(rv) for rv in reviews]
    return jsonify({"venue": v})


# ── API: Reviews ───────────────────────────────────────────────────────────────
@app.route("/api/venues/<int:venue_id>/reviews", methods=["POST"])
@login_required
def add_review(venue_id):
    user = current_user()
    data = request.json
    rating = data.get("rating")
    comment = (data.get("comment") or "").strip()

    if not rating or not (1 <= int(rating) <= 5):
        return jsonify({"error": "Rating must be 1-5"}), 400

    conn = get_conn()
    # Only allow review if user has visited
    visited = conn.execute("""
        SELECT id FROM reservations
        WHERE user_id=? AND venue_id=? AND status IN ('completed','confirmed')
    """, (user["id"], venue_id)).fetchone()
    if not visited:
        return jsonify({"error": "You must have a booking at this venue to review it"}), 403

    existing = conn.execute(
        "SELECT id FROM reviews WHERE user_id=? AND venue_id=?", (user["id"], venue_id)
    ).fetchone()
    if existing:
        conn.execute("UPDATE reviews SET rating=?, comment=? WHERE id=?",
                     (rating, comment, existing["id"]))
    else:
        conn.execute("INSERT INTO reviews (venue_id, user_id, rating, comment) VALUES (?,?,?,?)",
                     (venue_id, user["id"], rating, comment))
    conn.commit()
    return jsonify({"ok": True})


@app.route("/api/reviews/<int:review_id>/reply", methods=["POST"])
@login_required
def reply_review(review_id):
    user = current_user()
    data = request.json
    reply = (data.get("reply") or "").strip()
    if not reply:
        return jsonify({"error": "Reply required"}), 400

    conn = get_conn()
    review = conn.execute("SELECT * FROM reviews WHERE id=?", (review_id,)).fetchone()
    if not review:
        return jsonify({"error": "Not found"}), 404

    venue = conn.execute("SELECT * FROM venues WHERE id=?", (review["venue_id"],)).fetchone()
    if user["role"] not in ("admin",) and venue["manager_id"] != user["id"]:
        return jsonify({"error": "Forbidden"}), 403

    conn.execute("UPDATE reviews SET manager_reply=? WHERE id=?", (reply, review_id))
    conn.commit()
    return jsonify({"ok": True})


# ── API: Reservations ──────────────────────────────────────────────────────────
@app.route("/api/reservations", methods=["POST"])
@login_required
def make_reservation():
    user = current_user()
    data = request.json
    venue_id = data.get("venue_id")
    date = data.get("date")
    start_time = data.get("start_time")
    end_time = data.get("end_time")
    seat_type = data.get("seat_type", "desk")

    if not all([venue_id, date, start_time, end_time]):
        return jsonify({"error": "All fields required"}), 400

    # Validate date is not in the past
    try:
        booking_dt = datetime.strptime(f"{date} {start_time}", "%Y-%m-%d %H:%M")
        if booking_dt < datetime.now():
            return jsonify({"error": "Cannot book in the past"}), 400
    except ValueError:
        return jsonify({"error": "Invalid date/time format"}), 400

    conn = get_conn()

    # Race-condition safe: use INSERT OR IGNORE on the UNIQUE constraint
    try:
        conn.execute("""
            INSERT INTO reservations (user_id, venue_id, date, start_time, end_time, seat_type)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user["id"], venue_id, date, start_time, end_time, seat_type))
        conn.commit()
        res_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        return jsonify({"ok": True, "reservation_id": res_id})
    except sqlite3.IntegrityError:
        return jsonify({"error": "That slot is already booked. Please choose another time."}), 409


@app.route("/api/reservations")
@login_required
def get_reservations():
    user = current_user()
    conn = get_conn()
    rows = conn.execute("""
        SELECT r.*, v.name as venue_name, v.address as venue_address, v.image_url
        FROM reservations r JOIN venues v ON r.venue_id=v.id
        WHERE r.user_id=?
        ORDER BY r.date DESC, r.start_time DESC
    """, (user["id"],)).fetchall()
    return jsonify({"reservations": [dict(r) for r in rows]})


@app.route("/api/reservations/<int:res_id>/cancel", methods=["POST"])
@login_required
def cancel_reservation(res_id):
    user = current_user()
    conn = get_conn()
    res = conn.execute("SELECT * FROM reservations WHERE id=? AND user_id=?",
                       (res_id, user["id"])).fetchone()
    if not res:
        return jsonify({"error": "Not found"}), 404
    if res["status"] != "confirmed":
        return jsonify({"error": "Cannot cancel this reservation"}), 400

    booking_dt = datetime.strptime(f"{res['date']} {res['start_time']}", "%Y-%m-%d %H:%M")
    if datetime.now() >= booking_dt - timedelta(hours=1):
        return jsonify({"error": "Cannot cancel within 1 hour of booking"}), 400

    conn.execute("UPDATE reservations SET status='cancelled' WHERE id=?", (res_id,))
    conn.commit()
    return jsonify({"ok": True})


@app.route("/api/reservations/<int:res_id>/checkin", methods=["POST"])
@login_required
def checkin(res_id):
    """Simulate check-in to award points."""
    user = current_user()
    conn = get_conn()
    res = conn.execute(
        "SELECT * FROM reservations WHERE id=? AND user_id=? AND status='confirmed'",
        (res_id, user["id"])
    ).fetchone()
    if not res:
        return jsonify({"error": "Not found or already processed"}), 404

    points = 25
    conn.execute("UPDATE reservations SET status='completed', points_awarded=? WHERE id=?",
                 (points, res_id))
    conn.execute("UPDATE users SET points=points+? WHERE id=?", (points, user["id"]))
    conn.execute("""
        INSERT INTO points_ledger (user_id, delta, reason, reservation_id)
        VALUES (?, ?, 'Booking completed - check-in', ?)
    """, (user["id"], points, res_id))

    # Update membership tier
    total = conn.execute("SELECT points FROM users WHERE id=?", (user["id"],)).fetchone()["points"]
    tier = "Bronze"
    if total >= 500:
        tier = "Platinum"
    elif total >= 200:
        tier = "Gold"
    elif total >= 100:
        tier = "Silver"
    conn.execute("UPDATE users SET membership=? WHERE id=?", (tier, user["id"]))
    conn.commit()
    return jsonify({"ok": True, "points_awarded": points, "new_total": total + points})


# ── API: Rewards & Coupons ─────────────────────────────────────────────────────
@app.route("/api/rewards")
@login_required
def get_rewards():
    user = current_user()
    conn = get_conn()
    ledger = conn.execute("""
        SELECT * FROM points_ledger WHERE user_id=? ORDER BY created_at DESC LIMIT 30
    """, (user["id"],)).fetchall()
    u = conn.execute("SELECT points, membership FROM users WHERE id=?", (user["id"],)).fetchone()
    coupons = conn.execute("""
        SELECT c.*, v.name as venue_name FROM coupons c
        LEFT JOIN venues v ON c.venue_id=v.id
        WHERE c.user_id=? ORDER BY c.created_at DESC
    """, (user["id"],)).fetchall()

    available_rewards = [
        {"id": 1, "name": "Free Coffee", "description": "Get a free coffee at any cafe",
         "valid_at": "All cafes", "points_cost": 100, "discount_percent": 100, "type": "coffee"},
        {"id": 2, "name": "10% Discount", "description": "10% off your next booking",
         "valid_at": "All locations", "points_cost": 150, "discount_percent": 10, "type": "discount"},
        {"id": 3, "name": "Free Study Session", "description": "One free 2-hour booking",
         "valid_at": "All workspaces", "points_cost": 250, "discount_percent": 100, "type": "session"},
        {"id": 4, "name": "Priority Booking", "description": "Skip the queue for 1 month",
         "valid_at": "All locations", "points_cost": 350, "discount_percent": 0, "type": "priority"},
    ]

    bookings_count = conn.execute(
        "SELECT COUNT(*) FROM reservations WHERE user_id=?", (user["id"],)
    ).fetchone()[0]
    redeemed_count = conn.execute(
        "SELECT COUNT(*) FROM coupons WHERE user_id=? AND status='used'", (user["id"],)
    ).fetchone()[0]

    return jsonify({
        "points": u["points"],
        "membership": u["membership"],
        "total_bookings": bookings_count,
        "redeemed_count": redeemed_count,
        "ledger": [dict(l) for l in ledger],
        "coupons": [dict(c) for c in coupons],
        "available_rewards": available_rewards,
    })


@app.route("/api/rewards/redeem", methods=["POST"])
@login_required
def redeem_reward():
    user = current_user()
    data = request.json
    reward_id = data.get("reward_id")
    rewards_catalog = {
        1: {"name": "Free Coffee", "points_cost": 100, "discount_percent": 100},
        2: {"name": "10% Discount", "points_cost": 150, "discount_percent": 10},
        3: {"name": "Free Study Session", "points_cost": 250, "discount_percent": 100},
        4: {"name": "Priority Booking", "points_cost": 350, "discount_percent": 0},
    }
    reward = rewards_catalog.get(reward_id)
    if not reward:
        return jsonify({"error": "Invalid reward"}), 400

    conn = get_conn()
    u = conn.execute("SELECT points FROM users WHERE id=?", (user["id"],)).fetchone()
    if u["points"] < reward["points_cost"]:
        return jsonify({"error": "Insufficient points"}), 400

    code = "GS-" + secrets.token_hex(4).upper()
    qr_data = json.dumps({"code": code, "user_id": user["id"], "reward": reward["name"]})
    expires = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")

    conn.execute("""
        INSERT INTO coupons (code, user_id, discount_percent, points_cost, qr_data, expires_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (code, user["id"], reward["discount_percent"], reward["points_cost"], qr_data, expires))

    conn.execute("UPDATE users SET points=points-? WHERE id=?",
                 (reward["points_cost"], user["id"]))
    conn.execute("""
        INSERT INTO points_ledger (user_id, delta, reason)
        VALUES (?, ?, ?)
    """, (user["id"], -reward["points_cost"], f"Redeemed: {reward['name']}"))
    conn.commit()
    return jsonify({"ok": True, "code": code, "qr_data": qr_data})


@app.route("/api/coupons/validate", methods=["POST"])
@login_required
def validate_coupon():
    user = current_user()
    if user["role"] not in ("manager", "admin"):
        return jsonify({"error": "Forbidden"}), 403
    data = request.json
    code = (data.get("code") or "").strip().upper()
    conn = get_conn()
    coupon = conn.execute("SELECT * FROM coupons WHERE code=?", (code,)).fetchone()
    if not coupon:
        return jsonify({"valid": False, "error": "Coupon not found"}), 404
    if coupon["status"] == "used":
        return jsonify({"valid": False, "error": "Coupon already used"}), 400
    if coupon["expires_at"] and coupon["expires_at"] < datetime.now().strftime("%Y-%m-%d %H:%M:%S"):
        conn.execute("UPDATE coupons SET status='expired' WHERE id=?", (coupon["id"],))
        conn.commit()
        return jsonify({"valid": False, "error": "Coupon expired"}), 400

    conn.execute("UPDATE coupons SET status='used', used_at=datetime('now') WHERE id=?",
                 (coupon["id"],))
    conn.commit()
    return jsonify({"valid": True, "coupon": dict(coupon)})


# ── API: Admin ─────────────────────────────────────────────────────────────────
@app.route("/api/admin/stats")
@role_required("admin")
def admin_stats():
    conn = get_conn()
    stats = {
        "total_users": conn.execute("SELECT COUNT(*) FROM users WHERE role='student'").fetchone()[0],
        "total_bookings": conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0],
        "total_venues": conn.execute("SELECT COUNT(*) FROM venues WHERE active=1").fetchone()[0],
        "active_coupons": conn.execute("SELECT COUNT(*) FROM coupons WHERE status='active'").fetchone()[0],
    }
    popular = conn.execute("""
        SELECT v.name, v.type, COUNT(r.id) as booking_count
        FROM reservations r JOIN venues v ON r.venue_id=v.id
        GROUP BY v.id ORDER BY booking_count DESC LIMIT 5
    """).fetchall()
    stats["popular_venues"] = [dict(p) for p in popular]

    recent = conn.execute("""
        SELECT r.*, v.name as venue_name, u.name as user_name
        FROM reservations r
        JOIN venues v ON r.venue_id=v.id
        JOIN users u ON r.user_id=u.id
        ORDER BY r.created_at DESC LIMIT 10
    """).fetchall()
    stats["recent_bookings"] = [dict(r) for r in recent]
    return jsonify(stats)


@app.route("/api/admin/venues", methods=["GET"])
@role_required("admin")
def admin_get_venues():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM venues ORDER BY id").fetchall()
    venues = []
    for r in rows:
        v = dict(r)
        v["avg_rating"] = db.venue_avg_rating(v["id"], conn)
        venues.append(v)
    return jsonify({"venues": venues})


@app.route("/api/admin/venues", methods=["POST"])
@role_required("admin")
def admin_add_venue():
    data = request.json
    conn = get_conn()
    conn.execute("""
        INSERT INTO venues (name, type, address, distance_km, price_per_hour, wifi,
            power_outlets, quiet_zone, printing, coffee, total_seats, available_seats,
            operating_hours, description)
        VALUES (:name, :type, :address, :distance_km, :price_per_hour, :wifi,
            :power_outlets, :quiet_zone, :printing, :coffee, :total_seats, :available_seats,
            :operating_hours, :description)
    """, data)
    conn.commit()
    return jsonify({"ok": True})


@app.route("/api/admin/venues/<int:venue_id>", methods=["PUT"])
@role_required("admin")
def admin_update_venue(venue_id):
    data = request.json
    conn = get_conn()
    conn.execute("""
        UPDATE venues SET name=:name, type=:type, address=:address, distance_km=:distance_km,
            price_per_hour=:price_per_hour, wifi=:wifi, power_outlets=:power_outlets,
            quiet_zone=:quiet_zone, printing=:printing, coffee=:coffee, total_seats=:total_seats,
            available_seats=:available_seats, operating_hours=:operating_hours, description=:description
        WHERE id=:id
    """, {**data, "id": venue_id})
    conn.commit()
    return jsonify({"ok": True})


@app.route("/api/admin/venues/<int:venue_id>", methods=["DELETE"])
@role_required("admin")
def admin_delete_venue(venue_id):
    conn = get_conn()
    conn.execute("UPDATE venues SET active=0 WHERE id=?", (venue_id,))
    conn.commit()
    return jsonify({"ok": True})


@app.route("/api/admin/users")
@role_required("admin")
def admin_get_users():
    conn = get_conn()
    rows = conn.execute("""
        SELECT u.*, a.email FROM users u JOIN auth a ON u.auth_id=a.id ORDER BY u.created_at DESC
    """).fetchall()
    return jsonify({"users": [dict(r) for r in rows]})


@app.route("/api/admin/export/csv")
@role_required("admin")
def export_csv():
    export_type = request.args.get("type", "bookings")
    conn = get_conn()

    if export_type == "bookings":
        rows = conn.execute("""
            SELECT r.id, u.name as student, v.name as venue, r.date, r.start_time, r.end_time,
                r.seat_type, r.status, r.points_awarded, r.created_at
            FROM reservations r JOIN users u ON r.user_id=u.id JOIN venues v ON r.venue_id=v.id
            ORDER BY r.created_at DESC
        """).fetchall()
        headers = ["ID", "Student", "Venue", "Date", "Start", "End", "Seat Type", "Status", "Points", "Created"]
    elif export_type == "users":
        rows = conn.execute("""
            SELECT u.id, u.name, a.email, u.role, u.points, u.membership, u.created_at
            FROM users u JOIN auth a ON u.auth_id=a.id ORDER BY u.created_at DESC
        """).fetchall()
        headers = ["ID", "Name", "Email", "Role", "Points", "Membership", "Joined"]
    else:
        rows = []
        headers = []

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(list(row))

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=gostudy_{export_type}.csv"}
    )


@app.route("/api/admin/reservations")
@role_required("admin")
def admin_reservations():
    conn = get_conn()
    rows = conn.execute("""
        SELECT r.*, v.name as venue_name, u.name as user_name
        FROM reservations r
        JOIN venues v ON r.venue_id=v.id
        JOIN users u ON r.user_id=u.id
        ORDER BY r.date DESC, r.start_time DESC
        LIMIT 100
    """).fetchall()
    return jsonify({"reservations": [dict(r) for r in rows]})


@app.route("/api/admin/reservations/<int:res_id>/no_show", methods=["POST"])
@role_required("admin")
def mark_no_show(res_id):
    conn = get_conn()
    conn.execute("UPDATE reservations SET status='no_show' WHERE id=?", (res_id,))
    conn.commit()
    return jsonify({"ok": True})


if __name__ == "__main__":
    db.init_db()
    db.seed_db()
    app.run(debug=True, port=5000)
