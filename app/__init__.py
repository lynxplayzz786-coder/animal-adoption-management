"""Application Factory, error handlers, security headers, and health probe."""
from __future__ import annotations

import os
from datetime import datetime, timezone

from flask import Flask, jsonify, render_template
from sqlalchemy import text
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, db, login_manager
from config import resolve_config


def create_app(
    config_name: str | None = None, config_overrides: dict | None = None
) -> Flask:
    """Construct and configure the PawsHome Flask application."""
    app = Flask(__name__, instance_relative_config=True)

    cfg_obj = resolve_config(config_name)
    app.config.from_object(cfg_obj)
    if config_overrides:
        app.config.update(config_overrides)

    cfg_obj.validate(app.config)

    if app.config.get("ENV_NAME") == "production":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from app.blueprints.adopter import adopter_bp
    from app.blueprints.admin import admin_bp
    from app.blueprints.auth import auth_bp
    from app.blueprints.public import public_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(adopter_bp)
    app.register_blueprint(admin_bp)

    from app.cli import register_cli_commands

    register_cli_commands(app)

    @app.context_processor
    def inject_globals():
        return {
            "app_name": app.config.get("APP_NAME", "PawsHome"),
            "current_year": datetime.now(timezone.utc).year,
            "species_choices": app.config.get("SPECIES_CHOICES", []),
            "age_groups": app.config.get("AGE_GROUPS", []),
            "size_choices": app.config.get("SIZE_CHOICES", []),
            "vaccination_statuses": app.config.get("VACCINATION_STATUSES", []),
            "animal_statuses": app.config.get("ANIMAL_STATUSES", []),
        }

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        if app.config.get("ENV_NAME") == "production" or app.config.get(
            "SESSION_COOKIE_SECURE"
        ):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    @app.route("/health")
    def health_check():
        """Readiness probe verifying database connectivity."""
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify(
                {
                    "status": "ok",
                    "database": "connected",
                    "app": app.config.get("APP_NAME", "PawsHome"),
                }
            ), 200
        except Exception as exc:
            return jsonify(
                {
                    "status": "error",
                    "database": "disconnected",
                    "detail": str(exc),
                }
            ), 503

    @app.errorhandler(403)
    def forbidden_error(_err):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found_error(_err):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(_err):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    with app.app_context():
        from app import models  # noqa: F401

        db.create_all()

    return app
