import csv
import json
import math
import sqlite3
from pathlib import Path
from datetime import datetime

from flask import Flask, flash, jsonify, redirect, render_template, request, send_from_directory, session, url_for

app = Flask(__name__)
app.secret_key = "badmimate-development-key"
DATABASE = Path(__file__).with_name("badmimate.db")
DATA_DIR = Path(__file__).with_name("data")
GOR_SADEWA_PHOTOS = (
    "image.png",
    "Screenshot 2026-11-30 014902.png",
    "Screenshot 2026-11-30 015118.png",
)
GOR_FINARSIH_PHOTOS = (
    "image1.png",
    "image2.png",
    "image3.png",
)
GOR_AREA_PHOTOS = (
    "image1.png",
    "image2.png",
    "image3.png",
)
VENUE_IMAGE_DIRECTORIES = {"gorsadewa", "gorfinarsih", "gorarea"}


def _number(value):
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _format_price(value):
    amount = _number(value)
    return f"Rp{amount:,.0f}".replace(",", ".") if amount is not None else ""


def _price_label(lapangan):
    minimum = _format_price(lapangan.get("harga_per_jam_min"))
    maximum = _format_price(lapangan.get("harga_per_jam_max"))
    if minimum and maximum and minimum != maximum:
        return f"{minimum}–{maximum}"
    return minimum or maximum or "Hubungi pengelola"


def _time_label(value):
    value = (value or "").strip()
    return value[:5] if len(value) >= 5 and value[2] == ":" else value


def _csv_items(value):
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def load_courts():
    """Load venues and their court details from the consolidated dataset."""
    data_path = DATA_DIR / "data_gor.csv"
    if not data_path.exists():
        return None

    with data_path.open(newline="", encoding="utf-8-sig") as file:
        venue_rows = list(csv.DictReader(file))

    tones = ("purple", "green", "orange", "blue")
    result = []
    for index, row in enumerate(venue_rows, start=1):
        venue_id = (row.get("id_gor") or f"GOR-SLM-{index:03d}").strip()
        court_ids = _csv_items(row.get("daftar_id_lapangan"))
        court_names = _csv_items(row.get("daftar_nama_lapangan"))
        court_count = int(_number(row.get("jumlah_unit_tercatat")) or _number(row.get("jumlah_lapangan")) or 0)
        court_count = max(court_count, len(court_ids), len(court_names), 1)
        price = _price_label(row)
        individual_courts = []
        for court_index in range(court_count):
            individual_courts.append({
                "id": court_ids[court_index] if court_index < len(court_ids) else f"{venue_id}-{court_index + 1:02d}",
                "name": court_names[court_index] if court_index < len(court_names) else f"Lapangan {court_index + 1}",
                "floor": row.get("jenis_lantai", "").strip() or "Belum tersedia",
                "price": price,
                "price_min": row.get("harga_per_jam_min", "").strip(),
                "price_max": row.get("harga_per_jam_max", "").strip(),
                "package": row.get("harga_paket", "").strip(),
                "package_hours": row.get("durasi_paket_jam", "").strip(),
                "note": row.get("catatan_tarif", "").strip(),
                "status": row.get("status_lapangan", "").strip() or "Belum tersedia",
            })
        location_parts = [row.get("kecamatan", "").strip(), row.get("kabupaten", "").strip()]
        location = ", ".join(part for part in location_parts if part)
        hours = "–".join(filter(None, [_time_label(row.get("jam_buka")), _time_label(row.get("jam_tutup"))])) or "Informasi belum tersedia"
        priced_court = next((court for court in individual_courts if court["price"] != "Hubungi pengelola"), individual_courts[0])
        result.append({
            "id": venue_id,
            "name": row.get("nama_gor", "").strip(),
            "location": location or row.get("kabupaten", "").strip(),
            "address": row.get("alamat", "").strip(),
            "latitude": _number(row.get("latitude")),
            "longitude": _number(row.get("longitude")),
            "price": priced_court["price"],
            "tone": tones[(index - 1) % len(tones)],
            "description": row.get("deskripsi", "").strip() or "Informasi deskripsi venue belum tersedia.",
            "hours": hours,
            "facilities": row.get("fasilitas", "").strip() or "Informasi fasilitas belum tersedia.",
            "courts": f"{len(individual_courts)} lapangan",
            "court_details": individual_courts,
            "google_maps": row.get("link_google_maps", "").strip(),
            "contact": row.get("kontak", "").strip(),
            "verification": row.get("status_verifikasi", "").strip(),
            "photo_url": row.get("foto_url", "").strip(),
        })
    return result


def fallback_courts():
    return [
        {"name": "GOR Cempaka Badminton", "location": "Bandung", "price": "Rp80.000", "tone": "purple", "description": "Lapangan badminton nyaman untuk bermain santai, latihan rutin, dan sparring bersama komunitas.", "hours": "07.00–22.00", "facilities": "Parkir, kamar mandi, kantin, dan ruang tunggu", "courts": "1 lapangan", "court_details": []},
        {"name": "Arena Smash Jakarta", "location": "Jakarta Selatan", "price": "Rp95.000", "tone": "green", "description": "Venue badminton strategis dengan suasana nyaman untuk bermain bersama teman.", "hours": "06.00–23.00", "facilities": "Parkir, kamar mandi, mushola, dan kantin", "courts": "3 lapangan", "court_details": []},
        {"name": "Prima Badminton Center", "location": "Depok", "price": "Rp70.000", "tone": "orange", "description": "Lapangan pilihan untuk latihan dan pertandingan badminton komunitas.", "hours": "07.00–22.00", "facilities": "Parkir, kamar mandi, dan ruang tunggu", "courts": "2 lapangan", "court_details": []},
        {"name": "GOR Satria Mandala", "location": "Bekasi", "price": "Rp65.000", "tone": "blue", "description": "GOR badminton dengan akses mudah dan area bermain yang luas.", "hours": "08.00–22.00", "facilities": "Parkir, kamar mandi, dan kantin", "courts": "4 lapangan", "court_details": []},
        {"name": "Nusantara Badminton Hall", "location": "Tangerang", "price": "Rp85.000", "tone": "purple", "description": "Venue indoor untuk bermain badminton dengan keluarga, teman, atau komunitas.", "hours": "06.00–22.00", "facilities": "Parkir, kamar mandi, mushola, dan ruang tunggu", "courts": "3 lapangan", "court_details": []},
        {"name": "Victory Badminton Arena", "location": "Bogor", "price": "Rp75.000", "tone": "green", "description": "Lapangan badminton dengan suasana asri dan fasilitas yang mendukung permainan.", "hours": "07.00–21.00", "facilities": "Parkir, kamar mandi, dan kantin", "courts": "2 lapangan", "court_details": []},
    ]


def init_database():
    with sqlite3.connect(DATABASE) as connection:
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
        connection.execute("UPDATE profiles SET self_assessment = assessment WHERE self_assessment IS NULL")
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
            SELECT u.id, u.full_name, p.level, p.score, p.assessment,
                   COUNT(DISTINCT m.id),
                   COUNT(DISTINCT CASE WHEN m.result = 'Menang' THEN m.id END),
                   COUNT(DISTINCT CASE WHEN m.result = 'Kalah' THEN m.id END),
                   COUNT(DISTINCT r.id), AVG(r.stars)
            FROM users u
            LEFT JOIN profiles p ON p.user_id = u.id
            LEFT JOIN match_history m ON m.user_id = u.id
            LEFT JOIN received_ratings r ON r.user_id = u.id
            GROUP BY u.id, u.full_name, p.level, p.score, p.assessment
            ORDER BY p.score DESC, u.full_name COLLATE NOCASE
        """).fetchall()

    players = []
    for row in rows:
        assessment = json.loads(row[4]) if row[4] else {"groups": {}}
        groups = assessment.get("groups", {})
        players.append({
            "id": row[0], "name": row[1], "level": row[2] or "Belum dinilai",
            "score": row[3] or 0, "groups": groups, "matches": row[5] or 0,
            "wins": row[6] or 0, "losses": row[7] or 0,
            "reviews": row[8] or 0, "rating": round(row[9], 1) if row[9] else 0,
        })
    return players


def recalculate_profile_rating(connection, user_id):
    profile = connection.execute(
        "SELECT self_score, self_assessment FROM profiles WHERE user_id = ?", (user_id,)
    ).fetchone()
    if not profile:
        return
    self_score = float(profile[0] or 0)
    baseline = json.loads(profile[1]) if profile[1] else {"groups": {}}
    baseline_groups = baseline.get("groups", {})
    rating_rows = connection.execute(
        "SELECT stars, aspect_scores FROM match_ratings WHERE target_user_id = ?", (user_id,)
    ).fetchall()
    received_average = sum(row[0] for row in rating_rows) / len(rating_rows) if rating_rows else None
    final_score = self_score if received_average is None else round(self_score * 0.30 + received_average * 0.70, 2)
    level = "Pemula" if final_score < 2.5 else "Menengah" if final_score < 3.75 else "Jago"
    effective_groups = dict(baseline_groups)
    for aspect in baseline_groups:
        aspect_values = []
        for _, aspect_json in rating_rows:
            try:
                aspect_values.append(float(json.loads(aspect_json or "{}").get(aspect)))
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
        if aspect_values:
            effective_groups[aspect] = round(float(baseline_groups[aspect]) * 0.30 + sum(aspect_values) / len(aspect_values) * 0.70, 2)
    baseline["groups"] = effective_groups
    connection.execute(
        "UPDATE profiles SET score = ?, level = ?, assessment = ? WHERE user_id = ?",
        (final_score, level, json.dumps(baseline), user_id),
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
        "SELECT u.id, u.full_name, u.email, u.phone, p.level, p.assessment "
        "FROM users u LEFT JOIN profiles p ON p.user_id = u.id WHERE u.id = ?",
        (user_id,),
    ).fetchone()
    if not person:
        return None
    assessment = json.loads(person[5]) if person[5] else {}
    return {
        "id": person[0], "name": person[1], "email": person[2], "phone": person[3],
        "level": person[4] or "Belum dinilai", "rating": "—",
        "groups": assessment.get("groups", {}),
    }


def _room_payload(connection, room_id):
    room = connection.execute(
        "SELECT r.*, u.full_name, u.email, u.phone FROM rooms r "
        "JOIN users u ON u.id = r.owner_id WHERE r.id = ?", (room_id,)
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
            "SELECT u.email, u.full_name, mr.stars, mr.skill FROM match_ratings mr "
            "JOIN users u ON u.id = mr.target_user_id WHERE mr.match_id = ?", (match[0],)
        ).fetchall()
        matches.append({
            "id": match[1] or match[0], "serverId": match[0], "mode": match[2],
            "scoreA": match[3], "scoreB": match[4], "winner": match[5], "createdAt": match[6],
            "teamA": teams["A"], "teamB": teams["B"],
            "ratings": [{"email": row[0], "name": row[1], "rating": row[2], "skill": row[3]} for row in ratings],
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
        "renter": {"name": room[20], "email": room[21], "phone": room[22]},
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
                "SELECT u.email, u.full_name, mr.stars, mr.skill FROM match_ratings mr "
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
                    "ratings": [{"email": row[0], "name": row[1], "rating": row[2], "skill": row[3]} for row in ratings],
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
            "SELECT level, score, assessment, completed_at FROM profiles WHERE user_id = ?",
            (user[0],),
        ).fetchone()
        matches = connection.execute(
            "SELECT opponent, venue, played_at, result, score FROM match_history "
            "WHERE user_id = ? ORDER BY id DESC", (user[0],)
        ).fetchall()
        ratings = connection.execute(
            "SELECT reviewer, aspect, stars, review, created_at FROM received_ratings "
            "WHERE user_id = ? ORDER BY id DESC", (user[0],)
        ).fetchall()
        rating_activity_count = connection.execute(
            "SELECT COUNT(*) FROM match_ratings WHERE target_user_id = ?",
            (user[0],),
        ).fetchone()[0]

    assessment = json.loads(profile_data[2]) if profile_data else None
    assessment_groups = (assessment or {}).get("groups", {})
    current_score = profile_data[1] if profile_data else 0
    current_level = profile_data[0] if profile_data else "Belum dinilai"
    if ratings:
        received_average = round(sum(rating[2] for rating in ratings) / len(ratings), 2)
        assessment_groups = {**assessment_groups, "Rating pertandingan": received_average}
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
        assessment=assessment, matches=matches, ratings=ratings,
        wins=wins, losses=losses, matches_played=matches_played,
        win_rate=win_rate, score_for=score_for, score_against=score_against,
        has_match_ratings=rating_activity_count > 0,
        assessment_groups=assessment_groups, current_score=current_score, current_level=current_level,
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
                    if not room_id or not connection.execute(
                        "SELECT 1 FROM match_history WHERE user_id = ? AND played_at = ? AND score = ? AND venue = ?",
                        (player[0], played_at, score, room["place"]),
                    ).fetchone():
                        connection.execute(
                            "INSERT INTO match_history (user_id, opponent, venue, played_at, result, score) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            (player[0], opponent, room["place"], played_at, result, score),
                        )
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
                aspect_scores = {str(key): int(value) for key, value in (review.get("aspects") or {}).items()}
                skill = round(sum(aspect_scores.values()) / len(aspect_scores)) if aspect_scores else int(review.get("skill"))
            except (TypeError, ValueError):
                return jsonify({"error": "invalid_rating_value"}), 400
            if not 1 <= stars <= 5 or not 1 <= skill <= 5:
                return jsonify({"error": "invalid_rating_value"}), 400
            if aspect_scores and (len(aspect_scores) != 6 or any(not 1 <= value <= 5 for value in aspect_scores.values())):
                return jsonify({"error": "invalid_aspect_rating"}), 400
            target_id = target_ids[email]
            connection.execute(
                "INSERT OR REPLACE INTO match_ratings (match_id, reviewer_id, target_user_id, stars, skill, aspect_scores, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (match_id, user[0], target_id, stars, skill, json.dumps(aspect_scores), now),
            )
            connection.execute(
                "INSERT INTO received_ratings (user_id, reviewer, aspect, stars, review, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (target_id, user[1], "Match", stars, f"Skill {skill}/5", now),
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
    groups = {
        "Teknik pukulan": technique,
        "Footwork": assessment["footwork"],
        "Kondisi fisik": (assessment["stamina"] + assessment["agility"]) / 2,
        "Pengalaman bermain": assessment["experience"],
        "Taktik": assessment["tactics"],
        "Sikap di lapangan": (assessment["sportsmanship"] + assessment["enjoyment"]) / 2,
    }
    weights = {
        "Teknik pukulan": 0.35, "Footwork": 0.15, "Kondisi fisik": 0.15,
        "Pengalaman bermain": 0.15, "Taktik": 0.15, "Sikap di lapangan": 0.05,
    }
    score = round(sum(groups[name] * weights[name] for name in groups), 2)
    level = "Pemula" if score < 2.5 else "Menengah" if score < 3.75 else "Jago"
    saved_data = {"answers": assessment, "groups": groups, "weights": weights}

    with sqlite3.connect(DATABASE) as connection:
        connection.execute(
            "INSERT OR REPLACE INTO profiles "
            "(user_id, level, score, assessment, completed_at, self_score, self_level, self_assessment) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user[0], level, score, json.dumps(saved_data), datetime.now().isoformat(), score, level, json.dumps(saved_data)),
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
