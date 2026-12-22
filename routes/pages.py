"""Server-rendered pages. Data is loaded by the page's JavaScript from the API."""
from __future__ import annotations

from flask import (Blueprint, current_app, redirect, render_template, request, session,
                   url_for)

from .common import get_resume_or_404, get_screening_or_404

bp = Blueprint("pages", __name__)


@bp.get("/")
def dashboard():
    return render_template("dashboard.html", active="dashboard")


@bp.get("/screening/new")
def new_screening():
    return render_template("screening.html", active="new")


@bp.get("/screenings")
def history():
    return render_template("history.html", active="history")


@bp.get("/screenings/<sid>")
def results(sid):
    s = get_screening_or_404(sid)
    return render_template("results.html", active="history", screening_id=s["id"])


@bp.get("/candidates")
def candidates():
    return render_template("candidates.html", active="candidates")


@bp.get("/candidates/<rid>")
def candidate_details(rid):
    r = get_resume_or_404(rid)
    return render_template("candidate_details.html", active="candidates", resume_id=r["id"])


@bp.get("/reports")
def reports():
    return render_template("reports.html", active="reports")


@bp.get("/settings")
def settings():
    return render_template("settings.html", active="settings")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if not current_app.config.get("APP_PASSWORD"):
        return redirect(url_for("pages.dashboard"))
    err = None
    if request.method == "POST":
        check = current_app.extensions["check_password"]
        if check(request.form.get("username"), request.form.get("password")):
            session.clear()
            session["auth"] = True
            nxt = request.args.get("next", "")
            # only allow local redirects
            if not nxt.startswith("/") or nxt.startswith("//"):
                nxt = url_for("pages.dashboard")
            return redirect(nxt)
        err = "Incorrect username or password."
    return render_template("login.html", error=err), (401 if err else 200)


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("pages.login"))
