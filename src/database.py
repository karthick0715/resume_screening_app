"""SQLite persistence (standard library only).

One short-lived connection per operation keeps it safe to use from the Flask
request threads and the background screening worker at the same time. WAL
mode lets the dashboard read while a screening is writing.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS screenings (
    id               TEXT PRIMARY KEY,
    job_title        TEXT NOT NULL DEFAULT '',
    jd_text          TEXT NOT NULL DEFAULT '',
    jd_clean         TEXT NOT NULL DEFAULT '',
    jd_sections      TEXT NOT NULL DEFAULT '{}',
    jd_skills        TEXT NOT NULL DEFAULT '[]',
    top_n            INTEGER NOT NULL DEFAULT 10,
    status           TEXT NOT NULL DEFAULT 'draft',
    stage            TEXT NOT NULL DEFAULT '',
    progress_total   INTEGER NOT NULL DEFAULT 0,
    progress_done    INTEGER NOT NULL DEFAULT 0,
    error            TEXT NOT NULL DEFAULT '',
    model_name       TEXT NOT NULL DEFAULT '',
    created_at       TEXT NOT NULL,
    started_at       TEXT,
    completed_at     TEXT
);

CREATE TABLE IF NOT EXISTS resumes (
    id                 TEXT PRIMARY KEY,
    screening_id       TEXT NOT NULL REFERENCES screenings(id) ON DELETE CASCADE,
    original_filename  TEXT NOT NULL,
    stored_name        TEXT NOT NULL,
    ext                TEXT NOT NULL,
    size_bytes         INTEGER NOT NULL,
    sha256             TEXT NOT NULL,
    uploaded_at        TEXT NOT NULL,
    status             TEXT NOT NULL DEFAULT 'uploaded',
    error              TEXT NOT NULL DEFAULT '',
    text               TEXT NOT NULL DEFAULT '',
    clean_text         TEXT NOT NULL DEFAULT '',
    display_sections   TEXT NOT NULL DEFAULT '{}',
    used_fallback      INTEGER NOT NULL DEFAULT 0,
    name               TEXT NOT NULL DEFAULT '',
    email              TEXT NOT NULL DEFAULT '',
    phone              TEXT NOT NULL DEFAULT '',
    linkedin           TEXT NOT NULL DEFAULT '',
    github             TEXT NOT NULL DEFAULT '',
    ner                TEXT NOT NULL DEFAULT '{}',
    section_scores     TEXT NOT NULL DEFAULT '{}',
    evidence           TEXT NOT NULL DEFAULT '{}',
    matched_skills     TEXT NOT NULL DEFAULT '[]',
    missing_skills     TEXT NOT NULL DEFAULT '[]',
    raw_score          REAL,
    match_score        REAL,
    rank               INTEGER,
    shortlisted        INTEGER NOT NULL DEFAULT 0,
    UNIQUE (screening_id, sha256)
);

CREATE INDEX IF NOT EXISTS ix_resumes_screening ON resumes(screening_id);
CREATE INDEX IF NOT EXISTS ix_resumes_rank ON resumes(screening_id, rank);
CREATE INDEX IF NOT EXISTS ix_screenings_created ON screenings(created_at);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

JSON_FIELDS_SCREENING = {"jd_sections", "jd_skills"}
JSON_FIELDS_RESUME = {"display_sections", "ner", "section_scores", "evidence",
                      "matched_skills", "missing_skills"}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path):
        self.path = str(path)
        self._init_lock = threading.Lock()

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init(self):
        with self._init_lock, self.connect() as c:
            c.execute("PRAGMA journal_mode = WAL")
            c.executescript(SCHEMA)
            # a screening that was running when the server stopped cannot resume
            c.execute("UPDATE screenings SET status='failed', "
                      "error='The server restarted while this screening was running. "
                      "Please start it again.' WHERE status IN ('queued','running')")

    # ---- helpers -----------------------------------------------------------
    @staticmethod
    def _decode(row, json_fields):
        if row is None:
            return None
        d = dict(row)
        for f in json_fields:
            if f in d and isinstance(d[f], str):
                try:
                    d[f] = json.loads(d[f])
                except json.JSONDecodeError:
                    d[f] = None
        return d

    @staticmethod
    def _encode(values: dict, json_fields):
        return {k: (json.dumps(v) if k in json_fields else v) for k, v in values.items()}

    # ---- screenings --------------------------------------------------------
    def create_screening(self, sid: str, top_n: int):
        with self.connect() as c:
            c.execute("INSERT INTO screenings (id, top_n, created_at) VALUES (?,?,?)",
                      (sid, top_n, utcnow()))

    def get_screening(self, sid: str):
        with self.connect() as c:
            row = c.execute("SELECT * FROM screenings WHERE id=?", (sid,)).fetchone()
        return self._decode(row, JSON_FIELDS_SCREENING)

    def update_screening(self, sid: str, **values):
        if not values:
            return
        values = self._encode(values, JSON_FIELDS_SCREENING)
        cols = ", ".join(f"{k}=?" for k in values)
        with self.connect() as c:
            c.execute(f"UPDATE screenings SET {cols} WHERE id=?", (*values.values(), sid))

    def delete_screening(self, sid: str):
        with self.connect() as c:
            c.execute("DELETE FROM screenings WHERE id=?", (sid,))

    def list_screenings(self, include_drafts=False, limit=500):
        where = "" if include_drafts else "WHERE s.status != 'draft'"
        with self.connect() as c:
            rows = c.execute(f"""
                SELECT s.id, s.job_title, s.top_n, s.status, s.created_at, s.started_at,
                       s.completed_at, s.error, s.model_name,
                       COUNT(r.id) AS total_resumes,
                       SUM(CASE WHEN r.status='processed' THEN 1 ELSE 0 END) AS processed,
                       SUM(CASE WHEN r.status='failed' THEN 1 ELSE 0 END) AS failed,
                       SUM(r.shortlisted) AS shortlisted,
                       AVG(CASE WHEN r.status='processed' THEN r.match_score END) AS avg_score
                FROM screenings s LEFT JOIN resumes r ON r.screening_id = s.id
                {where}
                GROUP BY s.id ORDER BY s.created_at DESC LIMIT ?""", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def stale_drafts(self, older_than_iso: str):
        with self.connect() as c:
            rows = c.execute("SELECT id FROM screenings WHERE status='draft' AND created_at < ?",
                             (older_than_iso,)).fetchall()
        return [r["id"] for r in rows]

    # ---- resumes -----------------------------------------------------------
    def add_resume(self, **values):
        values = self._encode(values, JSON_FIELDS_RESUME)
        cols = ", ".join(values)
        qs = ", ".join("?" for _ in values)
        with self.connect() as c:
            c.execute(f"INSERT INTO resumes ({cols}) VALUES ({qs})", tuple(values.values()))

    def find_duplicate(self, sid: str, sha256: str):
        with self.connect() as c:
            row = c.execute("SELECT id, original_filename FROM resumes "
                            "WHERE screening_id=? AND sha256=?", (sid, sha256)).fetchone()
        return dict(row) if row else None

    def count_resumes(self, sid: str) -> int:
        with self.connect() as c:
            return c.execute("SELECT COUNT(*) FROM resumes WHERE screening_id=?",
                             (sid,)).fetchone()[0]

    def get_resume(self, rid: str):
        with self.connect() as c:
            row = c.execute("SELECT * FROM resumes WHERE id=?", (rid,)).fetchone()
        return self._decode(row, JSON_FIELDS_RESUME)

    def update_resume(self, rid: str, **values):
        values = self._encode(values, JSON_FIELDS_RESUME)
        cols = ", ".join(f"{k}=?" for k in values)
        with self.connect() as c:
            c.execute(f"UPDATE resumes SET {cols} WHERE id=?", (*values.values(), rid))

    def delete_resume(self, rid: str):
        with self.connect() as c:
            c.execute("DELETE FROM resumes WHERE id=?", (rid,))

    LIST_COLUMNS = ("id, screening_id, original_filename, ext, size_bytes, status, error, "
                    "name, email, phone, linkedin, github, raw_score, match_score, rank, "
                    "shortlisted, matched_skills, missing_skills, section_scores, used_fallback, "
                    "uploaded_at")

    def list_resumes(self, sid: str, shortlisted_only=False):
        q = f"SELECT {self.LIST_COLUMNS} FROM resumes WHERE screening_id=?"
        if shortlisted_only:
            q += " AND shortlisted=1"
        q += " ORDER BY CASE WHEN rank IS NULL THEN 1 ELSE 0 END, rank, uploaded_at"
        with self.connect() as c:
            rows = c.execute(q, (sid,)).fetchall()
        return [self._decode(r, JSON_FIELDS_RESUME) for r in rows]

    def list_resume_ids_for_processing(self, sid: str):
        with self.connect() as c:
            rows = c.execute("SELECT id, stored_name, original_filename FROM resumes "
                             "WHERE screening_id=? ORDER BY uploaded_at", (sid,)).fetchall()
        return [dict(r) for r in rows]

    def all_candidates(self, limit=2000):
        with self.connect() as c:
            rows = c.execute(f"""
                SELECT r.id, r.screening_id, r.original_filename, r.name, r.email, r.phone,
                       r.match_score, r.raw_score, r.rank, r.shortlisted, r.status,
                       r.matched_skills, r.missing_skills, s.job_title, s.completed_at
                FROM resumes r JOIN screenings s ON s.id = r.screening_id
                WHERE s.status = 'completed'
                ORDER BY s.completed_at DESC, r.rank LIMIT ?""", (limit,)).fetchall()
        return [self._decode(r, JSON_FIELDS_RESUME) for r in rows]

    # ---- dashboard ---------------------------------------------------------
    def dashboard_stats(self):
        with self.connect() as c:
            totals = c.execute("""
                SELECT COUNT(r.id) AS uploaded,
                       SUM(CASE WHEN r.status='processed' THEN 1 ELSE 0 END) AS processed,
                       SUM(CASE WHEN r.status='failed' THEN 1 ELSE 0 END) AS failed,
                       SUM(CASE WHEN r.shortlisted=1 THEN 1 ELSE 0 END) AS shortlisted,
                       SUM(CASE WHEN r.status='processed' AND r.shortlisted=0 THEN 1 ELSE 0 END)
                           AS not_shortlisted,
                       AVG(CASE WHEN r.status='processed' THEN r.match_score END) AS avg_score,
                       AVG(CASE WHEN r.status='processed' THEN r.raw_score END) AS avg_raw
                FROM resumes r JOIN screenings s ON s.id = r.screening_id
                WHERE s.status != 'draft'""").fetchone()
            n_screenings = c.execute(
                "SELECT COUNT(*) FROM screenings WHERE status='completed'").fetchone()[0]
            buckets = c.execute("""
                SELECT CAST(MIN(match_score, 99.999) / 10 AS INTEGER) AS b, COUNT(*) AS n
                FROM resumes r JOIN screenings s ON s.id = r.screening_id
                WHERE r.status='processed' AND s.status='completed' GROUP BY b""").fetchall()
            per_day = c.execute("""
                SELECT substr(s.created_at, 1, 10) AS day, COUNT(r.id) AS n
                FROM screenings s LEFT JOIN resumes r ON r.screening_id = s.id
                WHERE s.status != 'draft'
                GROUP BY day ORDER BY day DESC LIMIT 14""").fetchall()
        return {
            "totals": {k: (totals[k] or 0) for k in totals.keys()},
            "completed_screenings": n_screenings,
            "score_buckets": {int(r["b"]): r["n"] for r in buckets if r["b"] is not None},
            "per_day": [dict(r) for r in reversed(per_day)],
        }

    # ---- settings ----------------------------------------------------------
    def get_setting(self, key, default=None):
        with self.connect() as c:
            row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    def set_setting(self, key, value):
        with self.connect() as c:
            c.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                      "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (key, json.dumps(value)))
