"""Exports: CSV, Excel, PDF and a ZIP of resumes."""
from __future__ import annotations

import re
from datetime import datetime

from flask import Blueprint, Response, request

from src import report_generator as rg

from .common import error, get_screening_or_404, svc

bp = Blueprint("reports", __name__, url_prefix="/api")

FORMATS = {
    "csv": ("text/csv; charset=utf-8", "csv"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
    "pdf": ("application/pdf", "pdf"),
    "zip": ("application/zip", "zip"),
}


def _slug(title: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", title or "screening").strip("_")
    return (s or "screening")[:50]


@bp.get("/screenings/<sid>/export/<fmt>")
def export(sid, fmt):
    s = get_screening_or_404(sid)
    if fmt not in FORMATS:
        return error("Unknown export format.", 404)
    if s["status"] != "completed":
        return error("Exports are available once the screening has completed.", 409)

    scope = request.args.get("scope", "shortlist")
    rows = svc().db.list_resumes(s["id"], shortlisted_only=(scope != "all"))
    if scope == "all":
        rows = [r for r in rows if r["status"] in ("processed", "failed")]
    if not rows:
        return error("There are no candidates to export.", 404)

    mime, ext = FORMATS[fmt]
    stamp = datetime.now().strftime("%Y%m%d")
    label = "all_candidates" if scope == "all" else "shortlist"
    filename = f"{_slug(s['job_title'])}_{label}_{stamp}.{ext}"

    if fmt == "zip":
        files = []
        for r in rows:
            full = svc().db.get_resume(r["id"])
            path = svc().store.path(s["id"], full["stored_name"])
            if path.exists():
                prefix = f"{r['rank']:03d}_" if r.get("rank") else ""
                files.append((path, prefix + full["original_filename"]))
        if not files:
            return error("The resume files are no longer stored.", 404)
        body = rg.to_zip(files)
    else:
        df = rg.results_frame(s, rows)
        if fmt == "csv":
            body = rg.to_csv(df)
        elif fmt == "xlsx":
            body = rg.to_excel(df, s)
        else:
            total = svc().db.count_resumes(s["id"])
            body = rg.to_pdf(df, s, total)

    return Response(body, mimetype=mime,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
