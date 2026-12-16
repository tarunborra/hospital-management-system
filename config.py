import os


class Config:
    """Application configuration loaded from environment variables with safe local defaults."""

    BASE_DIR = os.path.abspath(os.path.dirname(__file__))

    # Security settings
    SECRET_KEY = os.environ.get("SECRET_KEY", "hms-dev-secret-key-change-in-production")

    # SQLite database file (created automatically on first run)
    DATABASE_PATH = os.environ.get(
        "DATABASE_PATH", os.path.join(BASE_DIR, "hospital_management.db")
    )

    # File upload settings (PDF health reports only, max 16 MB)
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads", "reports")
    ALLOWED_EXTENSIONS = {"pdf"}
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB
