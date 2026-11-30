import json
import math
import sqlite3
from pathlib import Path
from datetime import datetime

from flask import Flask, flash, jsonify, redirect, render_template, request, send_from_directory, session, url_for

from config import (
    DATA_DIR,
    DATABASE,
    GOR_AREA_PHOTOS,
    GOR_FINARSIH_PHOTOS,
    GOR_SADEWA_PHOTOS,
    SECRET_KEY,
    VENUE_IMAGE_DIRECTORIES,
)
from database import get_connection
from services.venue_service import _number, fallback_courts, load_courts

app = Flask(__name__)
app.secret_key = SECRET_KEY


def init_database():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                phone TEXT NOT NULL,
                password TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                level TEXT NOT NULL,
                score REAL NOT NULL,
                assessment TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        profile_columns = {row[1] for row in connection.execute("PRAGMA table_info(profiles)").fetchall()}
        if "self_score" not in profile_columns:
            connection.execute("ALTER TABLE profiles ADD COLUMN self_score REAL")
        if "self_level" not in profile_columns:
            connection.execute("ALTER TABLE profiles ADD COLUMN self_level TEXT")
        if "self_assessment" not in profile_columns:
            connection.execute("ALTER TABLE profiles ADD COLUMN self_assessment TEXT")
        connection.execute("UPDATE profiles SET self_score = score WHERE self_score IS NULL")
        connection.execute("UPDATE profiles SET self_level = level WHERE self_level IS NULL")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS match_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                opponent TEXT NOT NULL,
                venue TEXT NOT NULL,
                played_at TEXT NOT NULL,
                result TEXT NOT NULL,
                score TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS received_ratings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                reviewer TEXT NOT NULL,
                aspect TEXT NOT NULL,
                stars INTEGER NOT NULL,
                review TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS rooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                venue_id TEXT NOT NULL,
                venue_name TEXT NOT NULL,
                place TEXT NOT NULL,
                address TEXT,
                date_label TEXT NOT NULL,
                date_value TEXT NOT NULL,
                play_time TEXT NOT NULL,
                level TEXT NOT NULL,
                requirement TEXT NOT NULL,
                capacity INTEGER NOT NULL,
                join_mode TEXT NOT NULL,
                total REAL NOT NULL DEFAULT 0,
                price_per_person TEXT NOT NULL,
                tone TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                completed_at TEXT,
                FOREIGN KEY (owner_id) REFERENCES users(id)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS room_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                requested_at TEXT NOT NULL,
                approved_at TEXT,
                UNIQUE (room_id, user_id),
                FOREIGN KEY (room_id) REFERENCES rooms(id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS room_matches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room_id INTEGER NOT NULL,
                client_id TEXT,
                mode TEXT NOT NULL,
                score_a INTEGER NOT NULL,
                score_b INTEGER NOT NULL,
                winner TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE (room_id, client_id),
                FOREIGN KEY (room_id) REFERENCES rooms(id)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS match_players (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                team TEXT NOT NULL,
                position INTEGER NOT NULL,
                FOREIGN KEY (match_id) REFERENCES room_matches(id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS match_ratings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id INTEGER NOT NULL,
                reviewer_id INTEGER NOT NULL,
                target_user_id INTEGER NOT NULL,
                stars INTEGER NOT NULL,
                skill INTEGER NOT NULL,
                aspect_scores TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                UNIQUE (match_id, reviewer_id, target_user_id),
                FOREIGN KEY (match_id) REFERENCES room_matches(id),
                FOREIGN KEY (reviewer_id) REFERENCES users(id),
                FOREIGN KEY (target_user_id) REFERENCES users(id)
            )
        """)
        rating_columns = {row[1] for row in connection.execute("PRAGMA table_info(match_ratings)").fetchall()}
        if "aspect_scores" not in rating_columns:
            connection.execute("ALTER TABLE match_ratings ADD COLUMN aspect_scores TEXT NOT NULL DEFAULT '{}'")


def load_players():
    """Return public player profiles and their summarized match statistics."""
    with sqlite3.connect(DATABASE) as connection:
        rows = connection.execute("""
            SELECT u.id, u.full_name, p.level, p.score,
                   COUNT(DISTINCT m.id),
                   COUNT(DISTINCT CASE WHEN m.result = 'Menang' THEN m.id END),
                   COUNT(DISTINCT CASE WHEN m.result = 'Kalah' THEN m.id END),
                   COUNT(DISTINCT r.id), AVG(r.stars)
            FROM users u
            LEFT JOIN profiles p ON p.user_id = u.id
            LEFT JOIN match_history m ON m.user_id = u.id
            LEFT JOIN received_ratings r ON r.user_id = u.id
             GROUP BY u.id, u.full_name, p.level, p.score
            ORDER BY p.score DESC, u.full_name COLLATE NOCASE
        """).fetchall()

    players = []
    for row in rows:
        players.append({
            "id": row[0], "name": row[1], "level": row[2] or "Belum dinilai",
            "score": row[3] or 0, "matches": row[4] or 0,
            "wins": row[5] or 0, "losses": row[6] or 0,
            "reviews": row[7] or 0, "rating": round(row[3], 1) if row[3] else 0,
        })
    return players


def recalculate_profile_rating(connection, user_id):
    profile = connection.execute(
        "SELECT self_score FROM profiles WHERE user_id = ?", (user_id,)
    ).fetchone()
    if not profile:
        return
    self_score = float(profile[0] or 0)
    rating_rows = connection.execute(
        "SELECT stars FROM match_ratings WHERE target_user_id = ?", (user_id,)
    ).fetchall()
    received_average = sum(row[0] for row in rating_rows) / len(rating_rows) if rating_rows else None
    wins, losses = connection.execute(
        "SELECT "
        "COUNT(CASE WHEN result = 'Menang' THEN 1 END), "
        "COUNT(CASE WHEN result = 'Kalah' THEN 1 END) "
        "FROM match_history WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    total_matches = wins + losses
    win_score = 3.0 if not total_matches else 1 + (wins / total_matches * 4)

    if received_average is None and not total_matches:
        final_score = self_score
    else:
        peer_score = self_score if received_average is None else received_average
        final_score = round(
            self_score * 0.20 + peer_score * 0.60 + win_score * 0.20,
            2,
        )
    level = "Pemula" if final_score < 2.5 else "Menengah" if final_score < 3.75 else "Jago"
    connection.execute(
        "UPDATE profiles SET score = ?, level = ? WHERE user_id = ?",
        (final_score, level, user_id),
    )


init_database()


@app.route("/")
def index():
    rooms = _all_room_payloads()
    courts = load_courts() or fallback_courts()
    for court in courts:
        venue_name = court.get("name", "").casefold()
        if venue_name == "gor sadewa jogja badminton":
            photo_folder, photo_names = "gorsadewa", GOR_SADEWA_PHOTOS
        elif venue_name == "gor finarsih (jaya raya satria)":
            photo_folder, photo_names = "gorfinarsih", GOR_FINARSIH_PHOTOS
        elif venue_name == "gor area badminton":
            photo_folder, photo_names = "gorarea", GOR_AREA_PHOTOS
        else:
            photo_folder, photo_names = "", ()
        court["photos"] = [
            url_for("venue_image", filename=f"{photo_folder}/{filename}")
            for filename in photo_names
        ]
    return render_template(
        "index.html", rooms=rooms, courts=courts, players=load_players(),
        user=logged_in_user(),
    )


def _person_payload(connection, user_id):
    person = connection.execute(
        "SELECT u.id, u.full_name, u.email, u.phone, p.level, p.score "
        "FROM users u LEFT JOIN profiles p ON p.user_id = u.id WHERE u.id = ?",
        (user_id,),
    ).fetchone()
    if not person:
        return None
    return {
        "id": person[0], "name": person[1], "email": person[2], "phone": person[3],
        "level": person[4] or "Belum dinilai", "rating": round(person[5], 1) if person[5] else "—",
    }


def _room_payload(connection, room_id):
    room = connection.execute(
        "SELECT r.*, u.full_name, u.email, u.phone, p.level, p.score FROM rooms r "
        "JOIN users u ON u.id = r.owner_id "
        "LEFT JOIN profiles p ON p.user_id = r.owner_id WHERE r.id = ?", (room_id,)
    ).fetchone()
    if not room:
        return None
    participants = []
    pending = []
    members = connection.execute(
        "SELECT user_id, status FROM room_members WHERE room_id = ? ORDER BY id", (room_id,)
    ).fetchall()
    for user_id, status in members:
        person = _person_payload(connection, user_id)
        if person:
            if status == "approved":
                participants.append(person)
            elif status == "pending":
                pending.append(person)
    matches = []
    match_rows = connection.execute(
        "SELECT id, client_id, mode, score_a, score_b, winner, created_at FROM room_matches WHERE room_id = ? ORDER BY id",
        (room_id,),
    ).fetchall()
    for match in match_rows:
        teams = {"A": [], "B": []}
        players = connection.execute(
            "SELECT user_id, team FROM match_players WHERE match_id = ? ORDER BY position", (match[0],)
        ).fetchall()
        for player_id, team in players:
            person = _person_payload(connection, player_id)
            if person:
                teams[team].append(person)
        ratings = connection.execute(
            "SELECT u.email, u.full_name, mr.stars FROM match_ratings mr "
            "JOIN users u ON u.id = mr.target_user_id WHERE mr.match_id = ?", (match[0],)
        ).fetchall()
        matches.append({
            "id": match[1] or match[0], "serverId": match[0], "mode": match[2],
            "scoreA": match[3], "scoreB": match[4], "winner": match[5], "createdAt": match[6],
            "teamA": teams["A"], "teamB": teams["B"],
            "ratings": [{"email": row[0], "name": row[1], "rating": row[2]} for row in ratings],
        })
    approved_count = len(participants)
    return {
        "id": room[0], "serverId": room[0], "title": room[2], "venueId": room[3],
        "venueName": room[4], "place": room[5], "address": room[6] or "",
        "dateLabel": room[7], "date": room[7], "dateValue": room[8], "date_value": room[8], "time": room[9], "level": room[10],
        "requirement": room[11], "capacity": room[12], "mode": room[13],
        "total": room[14], "pricePerPerson": room[15], "price": room[15],
        "tone": room[16], "status": room[17], "completed": room[17] == "completed",
        "completedAt": room[19], "slots": f"{max(room[12] - approved_count, 0)} slot tersisa",
        "ownerEmail": room[21],
        "renter": {
            "name": room[20], "email": room[21], "phone": room[22],
            "level": room[23] or "Belum dinilai",
            "rating": round(room[24], 1) if room[24] is not None else "—",
        },
        "participants": participants, "joinRequests": pending, "matches": matches,
    }


def _all_room_payloads(include_completed=False, user_id=None):
    with sqlite3.connect(DATABASE) as connection:
        query = "SELECT id FROM rooms"
        params = []
        clauses = []
        if not include_completed:
            clauses.append("status = 'active'")
        if user_id is not None:
            clauses.append("id IN (SELECT room_id FROM room_members WHERE user_id = ? AND status = 'approved')")
            params.append(user_id)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY id DESC"
        ids = [row[0] for row in connection.execute(query, params).fetchall()]
        return [_room_payload(connection, room_id) for room_id in ids]


@app.get("/api/rooms")
def api_rooms():
    return jsonify({"rooms": _all_room_payloads()})


@app.get("/api/nearest-gors")
def api_nearest_gors():
    try:
        latitude = float(request.args.get("latitude"))
        longitude = float(request.args.get("longitude"))
    except (TypeError, ValueError):
        return jsonify({"error": "invalid_coordinates"}), 400
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        return jsonify({"error": "invalid_coordinates"}), 400

    def distance_km(target_latitude, target_longitude):
        earth_radius = 6371
        lat_delta = math.radians(target_latitude - latitude)
        lon_delta = math.radians(target_longitude - longitude)
        value = (math.sin(lat_delta / 2) ** 2 +
                 math.cos(math.radians(latitude)) * math.cos(math.radians(target_latitude)) *
                 math.sin(lon_delta / 2) ** 2)
        return earth_radius * 2 * math.atan2(math.sqrt(value), math.sqrt(1 - value))

    recommendations = []
    for venue in load_courts() or []:
        if venue.get("latitude") is None or venue.get("longitude") is None:
            continue
        recommendations.append({
            "id": venue["id"], "name": venue["name"], "location": venue["location"],
            "address": venue.get("address", ""), "latitude": venue["latitude"],
            "longitude": venue["longitude"],
            "distance_km": round(distance_km(venue["latitude"], venue["longitude"]), 2),
        })
    recommendations.sort(key=lambda item: item["distance_km"])
    return jsonify({"recommendations": recommendations})


@app.get("/api/profile/rooms")
def api_profile_rooms():
    user = logged_in_user()
    if not user:
        return jsonify({"error": "login_required"}), 401
    return jsonify({"rooms": _all_room_payloads(include_completed=True, user_id=user[0])})


@app.get("/api/profile/match-ratings")
def api_profile_match_ratings():
    user = logged_in_user()
    if not user:
        return jsonify({"error": "login_required"}), 401
    with sqlite3.connect(DATABASE) as connection:
        matches = connection.execute(
            "SELECT rm.id, rm.room_id, r.title, rm.mode, rm.score_a, rm.score_b, rm.winner, rm.created_at "
            "FROM room_matches rm JOIN rooms r ON r.id = rm.room_id "
            "JOIN match_players mp ON mp.match_id = rm.id WHERE mp.user_id = ? ORDER BY rm.created_at",
            (user[0],),
        ).fetchall()
        result = []
        for match in matches:
            ratings = connection.execute(
            "SELECT u.email, u.full_name, mr.stars FROM match_ratings mr "
                "JOIN users u ON u.id = mr.reviewer_id WHERE mr.match_id = ? AND mr.target_user_id = ?",
                (match[0], user[0]),
            ).fetchall()
            if not ratings:
                continue
            team = connection.execute(
                "SELECT team FROM match_players WHERE match_id = ? AND user_id = ?", (match[0], user[0])
            ).fetchone()
            own_score = match[4] if team and team[0] == "A" else match[5]
            opponent_score = match[5] if team and team[0] == "A" else match[4]
            result.append({
                "room": {"title": match[2]},
                "match": {
                    "id": match[0], "scoreA": match[4], "scoreB": match[5],
                    "ownScore": own_score, "opponentScore": opponent_score,
                    "winner": match[6], "result": "Menang" if own_score > opponent_score else "Kalah", "createdAt": match[7],
                "ratings": [{"email": row[0], "name": row[1], "rating": row[2]} for row in ratings],
                },
            })
    return jsonify({"entries": result})


@app.post("/api/rooms")
def api_create_room():
    user = logged_in_user()
    if not user:
        return jsonify({"error": "login_required"}), 401
    payload = request.get_json(silent=True) or {}
    venue_id = str(payload.get("venueId") or "").strip()
    venue = next((item for item in (load_courts() or []) if item["id"] == venue_id), None)
    required = (payload.get("title"), payload.get("date"), payload.get("dateLabel"), payload.get("time"))
    try:
        capacity = int(payload.get("capacity"))
        total = float(payload.get("total") or 0)
    except (TypeError, ValueError):
        capacity, total = 0, 0
    if not venue or not all(str(value or "").strip() for value in required) or capacity < 1:
        return jsonify({"error": "invalid_room_data"}), 400
    created_at = datetime.now().isoformat()
    with sqlite3.connect(DATABASE) as connection:
        cursor = connection.execute(
            "INSERT INTO rooms (owner_id, title, venue_id, venue_name, place, address, date_label, date_value, play_time, level, requirement, capacity, join_mode, total, price_per_person, tone, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user[0], str(payload["title"]).strip(), venue_id, venue["name"],
             venue["location"], venue.get("address", ""), str(payload["dateLabel"]),
             str(payload["date"]), str(payload["time"]), str(payload.get("level") or "Semua level"),
             str(payload.get("requirement") or "Tidak ada syarat khusus."), capacity,
             str(payload.get("mode") or "public"), total, str(payload.get("pricePerPerson") or "Hubungi pengelola"),
             str(payload.get("tone") or "green"), created_at),
        )
        room_id = cursor.lastrowid
        connection.execute(
            "INSERT INTO room_members (room_id, user_id, status, requested_at, approved_at) VALUES (?, ?, 'approved', ?, ?)",
            (room_id, user[0], created_at, created_at),
        )
        return jsonify({"room": _room_payload(connection, room_id)}), 201


@app.post("/api/rooms/<int:room_id>/join")
def api_join_room(room_id):
    user = logged_in_user()
    if not user:
        return jsonify({"error": "login_required"}), 401
    with sqlite3.connect(DATABASE) as connection:
        room = connection.execute("SELECT owner_id, capacity, join_mode, status FROM rooms WHERE id = ?", (room_id,)).fetchone()
        if not room or room[3] != "active":
            return jsonify({"error": "room_unavailable"}), 404
        if room[0] == user[0]:
            return jsonify({"error": "room_owner"}), 400
        existing = connection.execute("SELECT status FROM room_members WHERE room_id = ? AND user_id = ?", (room_id, user[0])).fetchone()
        if existing:
            return jsonify({"status": existing[0], "room": _room_payload(connection, room_id)})
        approved = connection.execute("SELECT COUNT(*) FROM room_members WHERE room_id = ? AND status = 'approved'", (room_id,)).fetchone()[0]
        if approved >= room[1]:
            return jsonify({"error": "room_full"}), 400
        status = "approved" if room[2] == "public" else "pending"
        now = datetime.now().isoformat()
        connection.execute(
            "INSERT INTO room_members (room_id, user_id, status, requested_at, approved_at) VALUES (?, ?, ?, ?, ?)",
            (room_id, user[0], status, now, now if status == "approved" else None),
        )
        return jsonify({"status": status, "room": _room_payload(connection, room_id)})


@app.post("/api/rooms/<int:room_id>/members/<int:member_id>/<action>")
def api_decide_member(room_id, member_id, action):
    user = logged_in_user()
    if not user:
        return jsonify({"error": "login_required"}), 401
    if action not in ("approve", "reject"):
        return jsonify({"error": "invalid_action"}), 400
    with sqlite3.connect(DATABASE) as connection:
        owner = connection.execute("SELECT owner_id FROM rooms WHERE id = ?", (room_id,)).fetchone()
        if not owner or owner[0] != user[0]:
            return jsonify({"error": "forbidden"}), 403
        status = "approved" if action == "approve" else "rejected"
        connection.execute(
            "UPDATE room_members SET status = ?, approved_at = ? WHERE room_id = ? AND user_id = ? AND status = 'pending'",
            (status, datetime.now().isoformat() if status == "approved" else None, room_id, member_id),
        )
        return jsonify({"room": _room_payload(connection, room_id)})


@app.post("/api/rooms/<int:room_id>/complete")
def api_complete_room(room_id):
    user = logged_in_user()
    if not user:
        return jsonify({"error": "login_required"}), 401
    with sqlite3.connect(DATABASE) as connection:
        owner = connection.execute("SELECT owner_id, status FROM rooms WHERE id = ?", (room_id,)).fetchone()
        if not owner or owner[0] != user[0]:
            return jsonify({"error": "forbidden"}), 403
        if owner[1] == "completed":
            return jsonify({"room": _room_payload(connection, room_id)})
        connection.execute("UPDATE rooms SET status = 'completed', completed_at = ? WHERE id = ?", (datetime.now().isoformat(), room_id))
        return jsonify({"room": _room_payload(connection, room_id)})


@app.get("/venue-images/<path:filename>")
def venue_image(filename):
    path_parts = Path(filename).parts
    if len(path_parts) > 1 and path_parts[0] in VENUE_IMAGE_DIRECTORIES:
        return send_from_directory(DATA_DIR / path_parts[0], "/".join(path_parts[1:]))
    return send_from_directory(DATA_DIR / "gorsadewa", filename)


@app.post("/register")
def register():
    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    password = request.form.get("password", "")
    confirmation = request.form.get("confirmation", "")

    if not all((full_name, email, phone, password, confirmation)):
        flash("Semua data pendaftaran wajib diisi.", "error")
    elif password != confirmation:
        flash("Konfirmasi password tidak sama.", "error")
    else:
        try:
            with sqlite3.connect(DATABASE) as connection:
                connection.execute(
                    "INSERT INTO users (full_name, email, phone, password) VALUES (?, ?, ?, ?)",
                    (full_name, email, phone, password),
                )
            flash("Pendaftaran berhasil. Silakan masuk dengan akun Anda.", "success")
        except sqlite3.IntegrityError:
            flash("Email tersebut sudah terdaftar.", "error")

    return redirect(url_for("index") + "#login")


@app.post("/login")
def login():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    with sqlite3.connect(DATABASE) as connection:
        user = connection.execute(
            "SELECT id, full_name, password FROM users WHERE email = ?", (email,)
        ).fetchone()

    if user and user[2] == password:
        session["user_id"] = user[0]
        session["user_name"] = user[1]
        flash(f"Selamat datang, {user[1]}!", "success")
        return redirect(url_for("profile"))

    flash("Email atau password salah.", "error")
    return redirect(url_for("index") + "#login")


def logged_in_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    with sqlite3.connect(DATABASE) as connection:
        return connection.execute(
            "SELECT id, full_name, email, phone FROM users WHERE id = ?", (user_id,)
        ).fetchone()


@app.route("/profile")
def profile():
    user = logged_in_user()
    if not user:
        flash("Silakan masuk terlebih dahulu.", "error")
        return redirect(url_for("index") + "#login")

    with sqlite3.connect(DATABASE) as connection:
        profile_data = connection.execute(
            "SELECT level, score, completed_at FROM profiles WHERE user_id = ?",
            (user[0],),
        ).fetchone()
        matches = connection.execute(
            "SELECT opponent, venue, played_at, result, score FROM match_history "
            "WHERE user_id = ? ORDER BY id DESC", (user[0],)
        ).fetchall()
        history_details = []
        for match in matches:
            room_match = connection.execute(
                "SELECT rm.id, r.title, r.venue_name, r.place, r.address, r.date_label, "
                "r.date_value, r.play_time, r.price_per_person, r.total "
                "FROM room_matches rm JOIN rooms r ON r.id = rm.room_id "
                "WHERE rm.created_at = ? AND r.place = ? AND "
                "(printf('%d - %d', rm.score_a, rm.score_b) = ? OR "
                "printf('%d - %d', rm.score_b, rm.score_a) = ?) "
                "ORDER BY rm.id DESC LIMIT 1",
                (match[2], match[1], match[4], match[4]),
            ).fetchone()
            participants = []
            if room_match:
                participants = [row[0] for row in connection.execute(
                    "SELECT u.full_name FROM match_players mp JOIN users u ON u.id = mp.user_id "
                    "WHERE mp.match_id = ? ORDER BY mp.position", (room_match[0],)
                ).fetchall()]
            history_details.append({
                "opponent": match[0], "venue": match[1], "played_at": match[2],
                "result": match[3], "score": match[4],
                "room_title": room_match[1] if room_match else "Pertandingan",
                "venue_name": room_match[2] if room_match else match[1],
                "address": room_match[4] if room_match else "",
                "date_label": room_match[5] if room_match else "",
                "date_value": room_match[6] if room_match else match[2],
                "time": room_match[7] if room_match else "",
                "price_per_person": room_match[8] if room_match else "Informasi belum tersedia",
                "total": room_match[9] if room_match else 0,
                "participants": participants,
            })
        ratings = connection.execute(
            "SELECT reviewer, aspect, stars, review, created_at FROM received_ratings "
            "WHERE user_id = ? ORDER BY id DESC", (user[0],)
        ).fetchall()
        rating_activity_count = connection.execute(
            "SELECT COUNT(*) FROM match_ratings WHERE target_user_id = ?",
            (user[0],),
        ).fetchone()[0]

    current_score = profile_data[1] if profile_data else 0
    current_level = profile_data[0] if profile_data else "Belum dinilai"
    wins = sum(1 for match in matches if match[3] == "Menang")
    losses = sum(1 for match in matches if match[3] == "Kalah")
    score_for = 0
    score_against = 0
    for match in matches:
        try:
            own_score, opponent_score = (int(value.strip()) for value in match[4].split("-", 1))
            score_for += own_score
            score_against += opponent_score
        except (AttributeError, TypeError, ValueError):
            continue
    matches_played = len(matches)
    win_rate = round(wins / matches_played * 100) if matches_played else 0
    return render_template(
        "profile.html", user=user, profile_data=profile_data,
        matches=matches, history_details=history_details, ratings=ratings,
        wins=wins, losses=losses, matches_played=matches_played,
        win_rate=win_rate, score_for=score_for, score_against=score_against,
        has_match_ratings=rating_activity_count > 0,
        current_score=current_score, current_level=current_level,
        section=request.args.get("section", "home"),
    )


@app.post("/match-history")
def save_match_history():
    """Save a completed room match for every registered participant."""
    user = logged_in_user()
    if not user:
        return jsonify({"error": "login_required"}), 401

    payload = request.get_json(silent=True) or {}
    room = payload.get("room") or {}
    team_a = payload.get("teamA") or []
    team_b = payload.get("teamB") or []
    score_a = payload.get("scoreA")
    score_b = payload.get("scoreB")
    if not room.get("place") or not team_a or not team_b or score_a is None or score_b is None:
        return jsonify({"error": "invalid_match"}), 400

    try:
        score_a = int(score_a)
        score_b = int(score_b)
    except (TypeError, ValueError):
        return jsonify({"error": "invalid_score"}), 400
    if score_a == score_b:
        return jsonify({"error": "draw_not_allowed"}), 400

    played_at = payload.get("createdAt") or datetime.now().strftime("%Y-%m-%d %H:%M")
    with sqlite3.connect(DATABASE) as connection:
        affected_user_ids = set()
        room_id = (room or {}).get("id")
        client_match_id = str(payload.get("clientMatchId") or "").strip() or None
        database_match_id = None
        if room_id:
            member = connection.execute(
                "SELECT 1 FROM room_members WHERE room_id = ? AND user_id = ? AND status = 'approved'",
                (room_id, user[0]),
            ).fetchone()
            if not member:
                return jsonify({"error": "room_membership_required"}), 403
            existing = connection.execute(
                "SELECT id FROM room_matches WHERE room_id = ? AND client_id = ?", (room_id, client_match_id)
            ).fetchone() if client_match_id else None
            if existing:
                database_match_id = existing[0]
            else:
                cursor = connection.execute(
                    "INSERT INTO room_matches (room_id, client_id, mode, score_a, score_b, winner, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (room_id, client_match_id, str(payload.get("mode") or "single"), score_a, score_b,
                     "A" if score_a > score_b else "B", played_at),
                )
                database_match_id = cursor.lastrowid
                for team_name, team in (("A", team_a), ("B", team_b)):
                    for position, person in enumerate(team):
                        player = connection.execute(
                            "SELECT id FROM users WHERE lower(email) = ?", (str(person.get("email", "")).strip().lower(),)
                        ).fetchone()
                        if player:
                            affected_user_ids.add(player[0])
                            connection.execute(
                                "INSERT OR IGNORE INTO match_players (match_id, user_id, team, position) VALUES (?, ?, ?, ?)",
                                (database_match_id, player[0], team_name, position),
                            )
        for team, opponent_team, result, score in (
            (team_a, team_b, "Menang" if score_a > score_b else "Kalah", f"{score_a} - {score_b}"),
            (team_b, team_a, "Menang" if score_b > score_a else "Kalah", f"{score_b} - {score_a}"),
        ):
            opponent = ", ".join(person.get("name", "Player") for person in opponent_team)
            for person in team:
                email = str(person.get("email", "")).strip().lower()
                if not email:
                    continue
                player = connection.execute(
                    "SELECT id FROM users WHERE lower(email) = ?", (email,)
                ).fetchone()
                if player:
                    affected_user_ids.add(player[0])
                    if not room_id or not connection.execute(
                        "SELECT 1 FROM match_history WHERE user_id = ? AND played_at = ? AND score = ? AND venue = ?",
                        (player[0], played_at, score, room["place"]),
                    ).fetchone():
                        connection.execute(
                            "INSERT INTO match_history (user_id, opponent, venue, played_at, result, score) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            (player[0], opponent, room["place"], played_at, result, score),
                        )
        for affected_user_id in affected_user_ids:
            recalculate_profile_rating(connection, affected_user_id)
    return jsonify({"saved": True, "matchId": database_match_id})


@app.post("/match-ratings")
def save_match_ratings():
    user = logged_in_user()
    if not user:
        return jsonify({"error": "login_required"}), 401
    payload = request.get_json(silent=True) or {}
    room_id = payload.get("roomId")
    client_match_id = str(payload.get("clientMatchId") or "").strip()
    reviews = payload.get("ratings") or []
    if not room_id or not client_match_id or not reviews:
        return jsonify({"error": "invalid_rating_data"}), 400
    with sqlite3.connect(DATABASE) as connection:
        match = connection.execute(
            "SELECT rm.id, rm.room_id FROM room_matches rm "
            "JOIN match_players mp ON mp.match_id = rm.id "
            "WHERE rm.room_id = ? AND rm.client_id = ? AND mp.user_id = ?",
            (room_id, client_match_id, user[0]),
        ).fetchone()
        if not match:
            return jsonify({"error": "match_not_found"}), 404
        match_id = match[0]
        if connection.execute(
            "SELECT 1 FROM match_ratings WHERE match_id = ? AND reviewer_id = ? LIMIT 1",
            (match_id, user[0]),
        ).fetchone():
            return jsonify({"error": "rating_already_saved"}), 409
        target_ids = {
            row[0]: row[1] for row in connection.execute(
                "SELECT u.email, u.id FROM users u JOIN match_players mp ON mp.user_id = u.id WHERE mp.match_id = ?",
                (match_id,),
            ).fetchall()
        }
        now = datetime.now().isoformat()
        rated_user_ids = set()
        for review in reviews:
            email = str(review.get("email") or "").strip().lower()
            if not email or email not in target_ids or target_ids[email] == user[0]:
                continue
            try:
                stars = int(review.get("rating"))
            except (TypeError, ValueError):
                return jsonify({"error": "invalid_rating_value"}), 400
            if not 1 <= stars <= 5:
                return jsonify({"error": "invalid_rating_value"}), 400
            skill = stars
            aspect_scores = {}
            target_id = target_ids[email]
            connection.execute(
                "INSERT OR REPLACE INTO match_ratings (match_id, reviewer_id, target_user_id, stars, skill, aspect_scores, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (match_id, user[0], target_id, stars, skill, json.dumps(aspect_scores), now),
            )
            connection.execute(
                "INSERT INTO received_ratings (user_id, reviewer, aspect, stars, review, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (target_id, user[1], "Match", stars, None, now),
            )
            rated_user_ids.add(target_id)
        for target_id in rated_user_ids:
            recalculate_profile_rating(connection, target_id)
    return jsonify({"saved": True})


@app.post("/profile/assessment")
def save_assessment():
    user = logged_in_user()
    if not user:
        return redirect(url_for("index") + "#login")

    fields = [
        "serve", "clear", "drop", "smash", "netting", "drive", "backhand",
        "return_service", "footwork", "stamina", "agility", "experience",
        "tactics", "sportsmanship", "enjoyment",
    ]
    try:
        assessment = {field: int(request.form[field]) for field in fields}
        if any(value < 1 or value > 5 for value in assessment.values()):
            raise ValueError
    except (KeyError, ValueError):
        flash("Lengkapi semua penilaian dengan pilihan yang tersedia.", "error")
        return redirect(url_for("profile"))

    technique = sum(assessment[field] for field in fields[:8]) / 8
    score = round(
        technique * 0.35
        + assessment["footwork"] * 0.15
        + ((assessment["stamina"] + assessment["agility"]) / 2) * 0.15
        + assessment["experience"] * 0.15
        + assessment["tactics"] * 0.15
        + ((assessment["sportsmanship"] + assessment["enjoyment"]) / 2) * 0.05,
        2,
    )
    level = "Pemula" if score < 2.5 else "Menengah" if score < 3.75 else "Jago"
    with sqlite3.connect(DATABASE) as connection:
        connection.execute(
            "INSERT OR REPLACE INTO profiles "
            "(user_id, level, score, assessment, completed_at, self_score, self_level, self_assessment) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user[0], level, score, "{}", datetime.now().isoformat(), score, level, None),
        )
        recalculate_profile_rating(connection, user[0])
    flash("Penilaian awal berhasil disimpan. Selamat datang di profilmu!", "success")
    return redirect(url_for("profile"))


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)
