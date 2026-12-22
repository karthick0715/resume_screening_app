"""Screening workflow API: JD, uploads, start, progress, history."""
from __future__ import annotations

import logging
import uuid

from flask import Blueprint, current_app, jsonify, request

from src.database import utcnow
from src.jd_parser import JDValidationError, analyse_jd, describe_sections
from src.storage import UploadRejected, display_name, sha256, validate_upload
from src.text_extraction import ExtractionError, extract_text_from_bytes

from .common import (clean_title, error, get_screening_or_404, parse_top_n, public_screening,
                     svc, valid_id)

bp = Blueprint("screening", __name__, url_prefix="/api")
log = logging.getLogger(__name__)


# ---------------------------------------------------------------- JD ----
@bp.post("/jd/extract")
def jd_extract():
    """Extract text from an uploaded JD file so the recruiter can preview/edit it."""
    f = request.files.get("file")
    if f is None or not f.filename:
        return error("Choose a Job Description file to upload.")
    cfg = current_app.config
    data = f.read()
    try:
        validate_upload(f.filename, data, cfg["ALLOWED_EXTENSIONS"],
                        cfg["MAX_FILE_SIZE_MB"] * 1024 * 1024)
        text = extract_text_from_bytes(data, f.filename, cfg["JD_UPLOAD_DIR"],
                                       max_pages=cfg["MAX_PDF_PAGES"],
                                       max_chars=cfg["MAX_TEXT_CHARS"])
    except (UploadRejected, ExtractionError) as exc:
        return error(str(exc), 422)
    if not text.strip():
        return error("No readable text was found in this file.", 422)
    return jsonify(filename=display_name(f.filename), text=text.strip(),
                   words=len(text.split()))


@bp.post("/jd/validate")
def jd_validate():
    body = request.get_json(silent=True) or {}
    try:
        a = analyse_jd(body.get("jd_text", ""), current_app.config["MIN_JD_WORDS"])
    except JDValidationError as exc:
        return error(str(exc), 422)
    return jsonify(valid=True, word_count=a["word_count"], skills=a["skills"],
                   sections=describe_sections(a["sections"]),
                   scoreable_sections=a["scoreable_sections"])


# ------------------------------------------------------- screenings ----
@bp.post("/screenings")
def create_screening():
    """Create a draft screening that resumes can be uploaded into."""
    sid = uuid.uuid4().hex
    default = svc().db.get_setting("default_top_n", current_app.config["DEFAULT_TOP_N"])
    svc().db.create_screening(sid, default)
    return jsonify(id=sid), 201


@bp.get("/screenings")
def list_screenings():
    rows = svc().db.list_screenings()
    for r in rows:
        r["avg_score"] = round(r["avg_score"], 1) if r["avg_score"] is not None else None
    return jsonify(screenings=rows)


@bp.get("/screenings/<sid>")
def get_screening(sid):
    s = get_screening_or_404(sid)
    out = public_screening(s)
    out["jd_text"] = s["jd_text"]
    out["jd_skills"] = s["jd_skills"]
    out["jd_sections"] = describe_sections(s["jd_sections"] or {})
    return jsonify(out)


@bp.delete("/screenings/<sid>")
def delete_screening(sid):
    s = get_screening_or_404(sid)
    if svc().jobs.is_active(s["id"]):
        return error("This screening is still running and cannot be deleted yet.", 409)
    svc().store.delete_group(s["id"])
    svc().db.delete_screening(s["id"])
    return jsonify(deleted=True)


# ---------------------------------------------------------- uploads ----
@bp.post("/screenings/<sid>/resumes")
def upload_resumes(sid):
    s = get_screening_or_404(sid)
    if s["status"] != "draft":
        return error("Resumes can only be added before screening starts.", 409)
    files = request.files.getlist("files")
    if not files:
        return error("No files were received.")

    cfg = current_app.config
    max_bytes = cfg["MAX_FILE_SIZE_MB"] * 1024 * 1024
    limit = cfg["MAX_RESUMES_PER_SCREENING"]
    count = svc().db.count_resumes(s["id"])
    results = []

    for f in files:
        name = display_name(f.filename)
        base = (f.filename or "").replace("\\", "/").split("/")[-1]
        if base.startswith("~$"):  # Office lock files, skipped as in the notebook
            results.append({"filename": name, "status": "skipped",
                            "message": "Temporary Office lock file skipped."})
            continue
        data = f.read()
        try:
            ext = validate_upload(f.filename, data, cfg["ALLOWED_EXTENSIONS"], max_bytes)
        except UploadRejected as exc:
            results.append({"filename": name, "status": "rejected", "message": str(exc)})
            continue
        digest = sha256(data)
        dup = svc().db.find_duplicate(s["id"], digest)
        if dup:
            results.append({"filename": name, "status": "duplicate",
                            "message": f"Same content as '{dup['original_filename']}' already uploaded."})
            continue
        if count >= limit:
            results.append({"filename": name, "status": "rejected",
                            "message": f"Limit of {limit} resumes per screening reached."})
            continue
        stored = svc().store.save(s["id"], data, ext)
        rid = uuid.uuid4().hex
        svc().db.add_resume(id=rid, screening_id=s["id"], original_filename=name,
                            stored_name=stored, ext=ext, size_bytes=len(data), sha256=digest,
                            uploaded_at=utcnow())
        count += 1
        results.append({"filename": name, "status": "uploaded", "id": rid,
                        "size_bytes": len(data)})

    ok = sum(1 for r in results if r["status"] == "uploaded")
    return jsonify(results=results, uploaded=ok, total_in_screening=count), 200


@bp.get("/screenings/<sid>/resumes")
def list_uploaded(sid):
    s = get_screening_or_404(sid)
    rows = svc().db.list_resumes(s["id"])
    return jsonify(resumes=[{"id": r["id"], "filename": r["original_filename"],
                             "size_bytes": r["size_bytes"], "status": r["status"]} for r in rows])


@bp.delete("/screenings/<sid>/resumes/<rid>")
def remove_resume(sid, rid):
    s = get_screening_or_404(sid)
    if s["status"] != "draft":
        return error("Resumes cannot be removed after screening has started.", 409)
    r = svc().db.get_resume(valid_id(rid))
    if r is None or r["screening_id"] != s["id"]:
        return error("Resume not found.", 404)
    svc().store.delete(s["id"], r["stored_name"])
    svc().db.delete_resume(r["id"])
    return jsonify(deleted=True, total_in_screening=svc().db.count_resumes(s["id"]))


# ------------------------------------------------------------ start ----
@bp.post("/screenings/<sid>/start")
def start_screening(sid):
    s = get_screening_or_404(sid)
    if s["status"] != "draft":
        return error("This screening has already been started.", 409)

    body = request.get_json(silent=True) or {}
    title = clean_title(body.get("job_title", ""))
    if not title:
        return error("Enter a Job Title.", 422)
    top_n = parse_top_n(body.get("top_n"))
    if top_n is None:
        return error("Top N must be a whole number between 1 and 1000.", 422)
    try:
        a = analyse_jd(body.get("jd_text", ""), current_app.config["MIN_JD_WORDS"])
    except JDValidationError as exc:
        return error(str(exc), 422)

    n = svc().db.count_resumes(s["id"])
    if n == 0:
        return error("Upload at least one resume before starting.", 422)

    svc().db.update_screening(
        s["id"], job_title=title, jd_text=body.get("jd_text", "").strip(),
        jd_clean=a["clean_text"], jd_sections=a["sections"], jd_skills=a["skills"],
        top_n=top_n, status="queued", stage="Waiting for the screening worker",
        progress_total=n, progress_done=0)
    svc().jobs.submit(s["id"], svc().engine.run, s["id"])
    log.info("Screening %s queued with %d resumes (top %d)", s["id"], n, top_n)

    message = None
    if top_n > n:
        message = (f"You asked for the top {top_n} candidates but uploaded {n} "
                   f"resume{'s' if n != 1 else ''}; all candidates will be shown.")
    return jsonify(id=s["id"], status="queued", total=n, message=message), 202


@bp.get("/screenings/<sid>/progress")
def progress(sid):
    s = get_screening_or_404(sid)
    total = s["progress_total"] or 0
    done = s["progress_done"] or 0
    pct = 100 if s["status"] == "completed" else (int(done * 100 / total) if total else 0)
    return jsonify(status=s["status"], stage=s["stage"], done=done, total=total,
                   percent=pct, error=s["error"])


@bp.patch("/screenings/<sid>/top-n")
def change_top_n(sid):
    s = get_screening_or_404(sid)
    if s["status"] != "completed":
        return error("The shortlist size can be changed once the screening has completed.", 409)
    top_n = parse_top_n((request.get_json(silent=True) or {}).get("top_n"))
    if top_n is None:
        return error("Top N must be a whole number between 1 and 1000.", 422)
    svc().engine.reapply_top_n(s["id"], top_n)
    return jsonify(top_n=top_n)
