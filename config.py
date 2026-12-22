"""Application configuration.

Every value can be overridden with an environment variable of the same name,
so the same code runs in Google Colab, on Windows 11 and on a Linux server.
No secrets are hard-coded: SECRET_KEY is read from the environment or generated
once and stored in the instance folder (which is excluded from version control).
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _load_secret_key(instance_dir: Path) -> str:
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    instance_dir.mkdir(parents=True, exist_ok=True)
    key_file = instance_dir / "secret_key"
    if key_file.exists():
        return key_file.read_text(encoding="utf-8").strip()
    key = secrets.token_hex(32)
    key_file.write_text(key, encoding="utf-8")
    return key


class Config:
    # ---- paths -------------------------------------------------------------
    DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR / "data")).resolve()
    INSTANCE_DIR = DATA_DIR / "instance"
    UPLOAD_DIR = DATA_DIR / "uploads"
    RESUME_UPLOAD_DIR = UPLOAD_DIR / "resumes"
    JD_UPLOAD_DIR = UPLOAD_DIR / "job_descriptions"
    OUTPUT_DIR = DATA_DIR / "outputs"
    LOG_DIR = DATA_DIR / "logs"
    DATABASE_PATH = DATA_DIR / "screening.db"

    # ---- security ----------------------------------------------------------
    SECRET_KEY = _load_secret_key(INSTANCE_DIR)
    # Optional login. When APP_PASSWORD is set, every page and API requires it.
    # Strongly recommended whenever the app is reachable through a public tunnel.
    APP_USERNAME = os.environ.get("APP_USERNAME", "admin")
    APP_PASSWORD = os.environ.get("APP_PASSWORD", "")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", False)

    # ---- upload limits -----------------------------------------------------
    ALLOWED_EXTENSIONS = {"pdf", "docx", "txt"}
    MAX_FILE_SIZE_MB = _env_int("MAX_FILE_SIZE_MB", 10)
    MAX_REQUEST_SIZE_MB = _env_int("MAX_REQUEST_SIZE_MB", 60)
    MAX_RESUMES_PER_SCREENING = _env_int("MAX_RESUMES_PER_SCREENING", 500)
    MAX_PDF_PAGES = _env_int("MAX_PDF_PAGES", 40)
    MAX_TEXT_CHARS = _env_int("MAX_TEXT_CHARS", 100_000)
    MAX_CONTENT_LENGTH = MAX_REQUEST_SIZE_MB * 1024 * 1024
    MIN_JD_WORDS = _env_int("MIN_JD_WORDS", 30)
    # Draft uploads that were never screened are deleted after this many hours.
    DRAFT_RETENTION_HOURS = _env_int("DRAFT_RETENTION_HOURS", 24)

    # ---- ML (values taken from Resume_Scanner.ipynb) -----------------------
    EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-large-en-v1.5")
    QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
    MAX_WORDS_PER_CHUNK = _env_int("MAX_WORDS_PER_CHUNK", 60)
    EMBED_BATCH_SIZE = _env_int("EMBED_BATCH_SIZE", 16)
    TOP_EVIDENCE = 3
    ENABLE_NER = _env_bool("ENABLE_NER", True)
    NER_MODEL = os.environ.get("NER_MODEL", "yashpwr/resume-ner-bert")
    NER_MIN_SCORE = 0.60
    HEADER_LINES = 40
    DEVICE = os.environ.get("DEVICE", "auto")  # auto | cpu | cuda

    # ---- app ---------------------------------------------------------------
    DEFAULT_TOP_N = _env_int("DEFAULT_TOP_N", 10)
    LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
    JSON_SORT_KEYS = False

    @classmethod
    def ensure_dirs(cls) -> None:
        for d in (cls.DATA_DIR, cls.INSTANCE_DIR, cls.RESUME_UPLOAD_DIR,
                  cls.JD_UPLOAD_DIR, cls.OUTPUT_DIR, cls.LOG_DIR):
            d.mkdir(parents=True, exist_ok=True)


class TestConfig(Config):
    TESTING = True
    ENABLE_NER = False
