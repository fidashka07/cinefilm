import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")
    ADMIN_EMAILS = {
        email.strip().lower()
        for email in os.getenv("ADMIN_EMAILS", "").split(",")
        if email.strip()
    }

    # Brevo API settings for transactional emails.
    BREVO_API_KEY = os.getenv("BREVO_API_KEY")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER")
    MAIL_DEFAULT_NAME = os.getenv("MAIL_DEFAULT_NAME", "CINEFILM")

    # "brevo" (default) or "console" to log emails in development.
    EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "brevo")

    # Public address used for links inside emails.
    SITE_URL = os.getenv(
        "SITE_URL",
        "https://cinefilm-c1ec.onrender.com",
    ).rstrip("/")

    database_url = os.getenv("DATABASE_URL", "sqlite:///cinefilm.db")

    if database_url.startswith("postgres://"):
        database_url = database_url.replace(
            "postgres://",
            "postgresql+psycopg://",
            1,
        )
    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace(
            "postgresql://",
            "postgresql+psycopg://",
            1,
        )

    SQLALCHEMY_DATABASE_URI = database_url

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    GIPHY_API_KEY = os.getenv("GIPHY_API_KEY")

    # "cloudinary" (default) or "local" for development.
    STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "cloudinary")

    # TMDB API Read Access Token (v4)
    TMDB_READ_ACCESS_TOKEN = (
        os.getenv("TMDB_READ_ACCESS_TOKEN")
        or os.getenv("TMDB_API_KEY")
    )

    TMDB_BASE_URL = "https://api.themoviedb.org/3"

    # HDFilmCehennemi changes its domain often, so it is set here
    # (or with the HDFILMCEHENNEMI_URL environment variable).
    # Leave it empty to hide the link.
    HDFILMCEHENNEMI_URL = os.getenv(
        "HDFILMCEHENNEMI_URL",
        "https://www.hdfilmcehennemi.nl",
    )

    WTF_CSRF_ENABLED = True
    MAX_CONTENT_LENGTH = 6 * 1024 * 1024