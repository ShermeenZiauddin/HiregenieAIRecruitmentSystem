import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


class Config:
    # Flask
    SECRET_KEY = os.getenv("SECRET_KEY", "super_secret_key")
    SESSION_PERMANENT = True
    PERMANENT_SESSION_LIFETIME = timedelta(days=1)
    # Lax allows the session cookie to be sent on top-level cross-site redirects
    # (e.g. coming back from Google OAuth). "Strict" would block it entirely.
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_HTTPONLY = True

    # File uploads
    UPLOAD_FOLDER = "resumes"
    ALLOWED_EXTENSIONS = {"pdf","docx"}

    # PostgreSQL
    POSTGRES_HOST = os.getenv("POSTGRES_HOST")
    POSTGRES_DB = os.getenv("POSTGRES_DB")
    POSTGRES_USER = os.getenv("POSTGRES_USER")
    POSTGRES_PASS = os.getenv("POSTGRES_PASS")
    POSTGRE_URL = os.getenv("DATABASE_URL")

    # MongoDB
    MONGODB_URI = os.getenv("MONGODB_URI")
    MONGO_DB_NAME = "resume_cache"
    MONGO_COLLECTION_NAME = "candidates"

    # OpenAI (used by GPT-powered AI monitor)
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False