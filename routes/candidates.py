"""Ranked results, candidate details and original resume files."""
from __future__ import annotations

from flask import Blueprint, jsonify, request, send_file

from src.jd_parser import SECTION_LABELS

from .common import (error, get_resume_or_404, get_screening_or_404, public_resume_row,
                     public_screening, svc)

bp = Blueprint("candidates", __name__, url_prefix="/api")

MIME = {"pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "txt": "text/plain; charset=utf-8"}


@bp.get("/screenings/<sid>/results")
def results(sid):
    """Ranked candidates. Default: the Top N shortlist. ?scope=all for everyone."""
    s = get_screening_or_404(sid)
    rows = svc().db.list_resumes(s["id"])
    processed = [r for r in rows if r["status"] == "processed"]
    failed = [r for r in rows if r["status"] == "failed"]
    scope = request.args.get("scope", "shortlist")
    shown = processed if scope == "all" else [r for r in processed if r["shortlisted"]]

    message = None
    if s["status"] == "completed" and s["top_n"] > len(processed):
        message = (f"Top {s['top_n']} was requested, but only {len(processed)} "
                   f"resume{'s were' if len(processed) != 1 else ' was'} processed "
                   f"successfully, so all of them are shown.")
    return jsonify(
        screening=public_screening(s) | {"jd_skills": s["jd_skills"]},
        summary={"total": len(rows), "processed": len(processed), "failed": len(failed),
                 "shortlisted": sum(1 for r in processed if r["shortlisted"])},
        message=message,
        candidates=[public_resume_row(r) for r in shown],
        failed=[{"id": r["id"], "filename": r["original_filename"], "error": r["error"]}
                for r in failed],
    )


@bp.get("/candidates")
def all_candidates():
    rows = svc().db.all_candidates()
    out = []
    for r in rows:
        d = public_resume_row(r)
        d["job_title"] = r["job_title"]
        d["screened_at"] = r["completed_at"]
        out.append(d)
    return jsonify(candidates=out)


@bp.get("/candidates/<rid>")
def candidate_detail(rid):
    r = get_resume_or_404(rid)
    s = svc().db.get_screening(r["screening_id"])
    sections = r["display_sections"] or {}
    # Only what was found in the resume; absent sections stay absent.
    profile = {k: sections[k] for k in ("summary", "education", "experience", "skills",
                                        "projects", "certifications", "achievements")
               if sections.get(k)}
    evidence = []
    for jd_sec, items in (r["evidence"] or {}).items():
        evidence.append({"jd_section": SECTION_LABELS.get(jd_sec, jd_sec),
                         "score": (r["section_scores"] or {}).get(jd_sec),
                         "items": items})
    ner = r["ner"] or {}
    designation = next((v[0] for k, v in ner.items() if "DESIGNATION" in k.upper() and v), "")
    return jsonify(
        id=r["id"],
        screening={"id": s["id"], "job_title": s["job_title"], "top_n": s["top_n"],
                   "completed_at": s["completed_at"]},
        row=public_resume_row(r),
        contact={"email": r["email"], "phone": r["phone"], "linkedin": r["linkedin"],
                 "github": r["github"]},
        designation=designation,
        profile=profile,
        used_fallback=bool(r["used_fallback"]),
        section_scores={SECTION_LABELS.get(k, k): v for k, v in (r["section_scores"] or {}).items()},
        evidence=evidence,
        extracted_text=r["text"],
    )


@bp.get("/candidates/<rid>/file")
def candidate_file(rid):
    """Original uploaded resume. PDFs and TXT open inline; DOCX downloads."""
    r = get_resume_or_404(rid)
    try:
        path = svc().store.path(r["screening_id"], r["stored_name"])
    except ValueError:
        return error("File not available.", 404)
    if not path.exists():
        return error("The original file is no longer stored.", 404)
    download = request.args.get("download") == "1" or r["ext"] == "docx"
    resp = send_file(path, mimetype=MIME.get(r["ext"], "application/octet-stream"),
                     as_attachment=download, download_name=r["original_filename"],
                     max_age=0)
    if r["ext"] == "txt":
        resp.headers["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return resp
