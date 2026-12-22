"""Helpers shared by the API blueprints."""
from __future__ import annotations

import re

from flask import abort, current_app, jsonify

_ID = re.compile(r"^[0-9a-f]{32}$")


def svc():
    return current_app.extensions["services"]


def valid_id(value: str) -> str:
    if not value or not _ID.match(value):
        abort(404, description="Not found.")
    return value


def error(message: str, status: int = 400, **extra):
    return jsonify(error=message, **extra), status


def get_screening_or_404(sid: str) -> dict:
    s = svc().db.get_screening(valid_id(sid))
    if s is None:
        abort(404, description="Screening not found.")
    return s


def get_resume_or_404(rid: str) -> dict:
    r = svc().db.get_resume(valid_id(rid))
    if r is None:
        abort(404, description="Candidate not found.")
    return r


def parse_top_n(value, default=10, maximum=1000):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    if n < 1 or n > maximum:
        return None
    return n


def clean_title(value: str) -> str:
    title = re.sub(r"[\x00-\x1f\x7f]", " ", value or "").strip()
    return re.sub(r"\s{2,}", " ", title)[:150]


def public_screening(s: dict) -> dict:
    """Screening fields safe to send to the browser (no file paths)."""
    keys = ("id", "job_title", "top_n", "status", "stage", "progress_total", "progress_done",
            "error", "model_name", "created_at", "started_at", "completed_at")
    return {k: s.get(k) for k in keys}


def public_resume_row(r: dict) -> dict:
    return {
        "id": r["id"],
        "screening_id": r.get("screening_id"),
        "rank": r.get("rank"),
        "name": r.get("name") or "",
        "filename": r["original_filename"],
        "ext": r.get("ext"),
        "size_bytes": r.get("size_bytes"),
        "email": r.get("email") or "",
        "phone": r.get("phone") or "",
        "match_score": r.get("match_score"),
        "raw_score": round(r["raw_score"], 4) if r.get("raw_score") is not None else None,
        "matched_skills": r.get("matched_skills") or [],
        "missing_skills": r.get("missing_skills") or [],
        "status": r.get("status"),
        "error": r.get("error") or "",
        "shortlisted": bool(r.get("shortlisted")),
    }
