"""Dashboard statistics API."""
from __future__ import annotations

from flask import Blueprint, jsonify

from .common import svc

bp = Blueprint("dashboard", __name__, url_prefix="/api")


@bp.get("/dashboard")
def dashboard():
    db = svc().db
    stats = db.dashboard_stats()
    t = stats["totals"]
    recent = db.list_screenings(limit=8)
    buckets = [stats["score_buckets"].get(i, 0) for i in range(10)]
    return jsonify(
        totals={
            "uploaded": t["uploaded"],
            "processed": t["processed"],
            "failed": t["failed"],
            "shortlisted": t["shortlisted"],
            "not_shortlisted": t["not_shortlisted"],
            "avg_match_score": round(t["avg_score"], 1) if t["avg_score"] else None,
            "avg_raw_score": round(t["avg_raw"], 4) if t["avg_raw"] else None,
            "completed_screenings": stats["completed_screenings"],
        },
        score_distribution={"labels": [f"{i*10}-{i*10+10}" for i in range(10)],
                            "counts": buckets},
        activity=stats["per_day"],
        recent=[{k: r[k] for k in ("id", "job_title", "status", "created_at", "completed_at",
                                   "total_resumes", "shortlisted", "top_n")} for r in recent],
    )
