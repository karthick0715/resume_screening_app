"""Settings and system status."""
from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from .common import error, parse_top_n, svc

bp = Blueprint("settings", __name__, url_prefix="/api")


@bp.get("/settings")
def get_settings():
    cfg = current_app.config
    s = svc()
    return jsonify(
        default_top_n=s.db.get_setting("default_top_n", cfg["DEFAULT_TOP_N"]),
        system={
            "embedding_model": cfg["EMBEDDING_MODEL"],
            "embedding_model_loaded": s.embedder.loaded,
            "device": s.embedder.device or cfg["DEVICE"],
            "ner_enabled": cfg["ENABLE_NER"],
            "ner_model": cfg["NER_MODEL"],
            "ner_available": s.ner.available,
            "chunk_words": cfg["MAX_WORDS_PER_CHUNK"],
            "allowed_extensions": sorted(cfg["ALLOWED_EXTENSIONS"]),
            "max_file_size_mb": cfg["MAX_FILE_SIZE_MB"],
            "max_request_size_mb": cfg["MAX_REQUEST_SIZE_MB"],
            "max_resumes_per_screening": cfg["MAX_RESUMES_PER_SCREENING"],
            "min_jd_words": cfg["MIN_JD_WORDS"],
            "auth_enabled": bool(cfg.get("APP_PASSWORD")),
        },
    )


@bp.put("/settings")
def update_settings():
    body = request.get_json(silent=True) or {}
    top_n = parse_top_n(body.get("default_top_n"))
    if top_n is None:
        return error("Default Top N must be a whole number between 1 and 1000.", 422)
    svc().db.set_setting("default_top_n", top_n)
    return jsonify(default_top_n=top_n)


@bp.post("/model/warmup")
def warmup():
    """Load the embedding model in the background so the first screening is faster."""
    s = svc()
    if s.embedder.loaded:
        return jsonify(status="loaded")
    s.jobs.warm_up(s.embedder.load)
    return jsonify(status="loading"), 202


@bp.get("/limits")
def limits():
    cfg = current_app.config
    return jsonify(allowed_extensions=sorted(cfg["ALLOWED_EXTENSIONS"]),
                   max_file_size_mb=cfg["MAX_FILE_SIZE_MB"],
                   max_request_size_mb=cfg["MAX_REQUEST_SIZE_MB"],
                   max_resumes=cfg["MAX_RESUMES_PER_SCREENING"],
                   min_jd_words=cfg["MIN_JD_WORDS"],
                   default_top_n=svc().db.get_setting("default_top_n", cfg["DEFAULT_TOP_N"]))
