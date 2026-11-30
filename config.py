from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "badmimate.db"
DATA_DIR = BASE_DIR / "data"
SECRET_KEY = "badmimate-development-key"

GOR_SADEWA_PHOTOS = (
    "image.png",
    "Screenshot 2026-11-30 014902.png",
    "Screenshot 2026-11-30 015118.png",
)
GOR_FINARSIH_PHOTOS = ("image1.png", "image2.png", "image3.png")
GOR_AREA_PHOTOS = ("image1.png", "image2.png", "image3.png")
VENUE_IMAGE_DIRECTORIES = {"gorsadewa", "gorfinarsih", "gorarea"}
