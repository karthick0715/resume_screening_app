"""AI-Powered Resume Screening System - Flask application entry point.

Run locally:      python app.py               (development server)
Run production:   waitress-serve --port=5000 --call app:create_app      (Windows)
                  gunicorn -w 1 --threads 8 -b 0.0.0.0:5000 "app:create_app()"  (Linux)
Use a single worker process: screenings run on an in-process background thread.
"""
from __future__ import annotations

import hmac
import logging
import os
from datetime import datetime, timedelta, timezone
from logging.handlers import RotatingFileHandler

from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from config import Config
from src.database import Database
from src.embedding import Embedder
from src.jobs import JobManager
from src.resume_parser import NerExtractor
from src.resume_screening import ScreeningEngine
from src.storage import FileStore


class Services:
    """Long-lived objects shared by all requests."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.db = Database(cfg.DATABASE_PATH)
        self.db.init()
        self.store = FileStore(cfg.RESUME_UPLOAD_DIR)
        self.embedder = Embedder(cfg.EMBEDDING_MODEL, cfg.QUERY_PREFIX,
                                 cfg.MAX_WORDS_PER_CHUNK, cfg.EMBED_BATCH_SIZE, cfg.DEVICE)
        self.ner = NerExtractor(cfg.NER_MODEL, cfg.ENABLE_NER, cfg.NER_MIN_SCORE, cfg.DEVICE)
        self.engine = ScreeningEngine(self.db, self.store, self.embedder, self.ner, cfg)
        self.jobs = JobManager(max_workers=1)

    def cleanup_stale_drafts(self):
        cutoff = (datetime.now(timezone.utc)
                  - timedelta(hours=self.cfg.DRAFT_RETENTION_HOURS)).isoformat(timespec="seconds")
        for sid in self.db.stale_drafts(cutoff):
            self.store.delete_group(sid)
            self.db.delete_screening(sid)


def _configure_logging(cfg):
    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    root = logging.getLogger()
    root.setLevel(cfg.LOG_LEVEL)
    if not any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        fh = RotatingFileHandler(cfg.LOG_DIR / "app.log", maxBytes=5_000_000, backupCount=3,
                                 encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    if not any(type(h) is logging.StreamHandler for h in root.handlers):
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)


def create_app(config_class=Config, services: Services | None = None) -> Flask:
    config_class.ensure_dirs()
    _configure_logging(config_class)

    app = Flask(__name__)
    app.config.from_object(config_class)
    svc = services or Services(config_class)
    app.extensions["services"] = svc
    svc.cleanup_stale_drafts()

    from routes import register_blueprints
    register_blueprints(app)

    # ---- optional login ----------------------------------------------------
    @app.before_request
    def require_login():
        if not app.config.get("APP_PASSWORD"):
            return None
        if request.endpoint in ("pages.login", "static", "api_health"):
            return None
        if session.get("auth"):
            return None
        if request.path.startswith("/api/"):
            return jsonify(error="Authentication required."), 401
        return redirect(url_for("pages.login", next=request.path))

    # ---- CSRF: mutating API calls must carry a custom header ---------------
    # Browsers cannot add custom headers to cross-site requests without a CORS
    # preflight, which this app never approves, so this blocks CSRF.
    @app.before_request
    def csrf_header_check():
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.path.startswith("/api/"):
            if request.headers.get("X-Requested-With") != "XMLHttpRequest":
                return jsonify(error="Missing X-Requested-With header."), 400
        return None

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
            "font-src 'self' https://cdn.jsdelivr.net https://fonts.gstatic.com; "
            "img-src 'self' data:; frame-src 'self'; object-src 'none'; base-uri 'self'")
        if request.path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    # ---- errors: JSON for the API, friendly page otherwise -----------------
    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_e):
        msg = (f"Upload too large. Each request may carry at most "
               f"{app.config['MAX_REQUEST_SIZE_MB']} MB.")
        if request.path.startswith("/api/"):
            return jsonify(error=msg), 413
        return render_template("error.html", code=413, message=msg), 413

    @app.errorhandler(HTTPException)
    def http_error(e):
        if request.path.startswith("/api/"):
            return jsonify(error=e.description or e.name), e.code
        return render_template("error.html", code=e.code, message=e.description), e.code

    @app.errorhandler(Exception)
    def unhandled(e):
        app.logger.exception("Unhandled error: %s", e)
        if request.path.startswith("/api/"):
            return jsonify(error="An internal error occurred."), 500
        return render_template("error.html", code=500,
                               message="An internal error occurred."), 500

    @app.get("/api/health", endpoint="api_health")
    def health():
        return jsonify(status="ok", model_loaded=svc.embedder.loaded)

    @app.context_processor
    def inject_globals():
        return {"auth_enabled": bool(app.config.get("APP_PASSWORD")),
                "now_year": datetime.now().year}

    # Verify a login password in constant time (used by routes.pages).
    app.extensions["check_password"] = lambda u, p: (
        hmac.compare_digest(u or "", app.config["APP_USERNAME"]) and
        hmac.compare_digest(p or "", app.config["APP_PASSWORD"]))

    if os.environ.get("PRELOAD_MODEL", "0") == "1":
        svc.jobs.warm_up(svc.embedder.load)

    return app


if __name__ == "__main__":
    application = create_app()
    port = int(os.environ.get("PORT", 5000))
    host = os.environ.get("HOST", "127.0.0.1")
    if os.environ.get("USE_DEV_SERVER", "0") == "1":
        application.run(host=host, port=port, debug=False, threaded=True)
    else:
        from waitress import serve

        logging.getLogger(__name__).info("Serving on http://%s:%s", host, port)
        serve(application, host=host, port=port, threads=8, max_request_body_size=Config.MAX_CONTENT_LENGTH)
