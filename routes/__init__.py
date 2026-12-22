from flask import Flask


def register_blueprints(app: Flask) -> None:
    from .candidates import bp as candidates_bp
    from .dashboard import bp as dashboard_bp
    from .pages import bp as pages_bp
    from .reports import bp as reports_bp
    from .screening import bp as screening_bp
    from .settings import bp as settings_bp

    for bp in (pages_bp, dashboard_bp, screening_bp, candidates_bp, reports_bp, settings_bp):
        app.register_blueprint(bp)
