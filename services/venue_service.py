import csv

from config import DATA_DIR


def _number(value):
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _format_price(value):
    amount = _number(value)
    return f"Rp{amount:,.0f}".replace(",", ".") if amount is not None else ""


def _price_label(court):
    minimum = _format_price(court.get("harga_per_jam_min"))
    maximum = _format_price(court.get("harga_per_jam_max"))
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
        location = ", ".join(
            part for part in (row.get("kecamatan", "").strip(), row.get("kabupaten", "").strip()) if part
        )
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
