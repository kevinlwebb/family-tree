"""Application factory for the Family Tree Flask template."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from flask import Flask, render_template

from .config import CONFIG_MAP, DevelopmentConfig, resolve_database_uri
from .extensions import csrf, db, migrate


def create_app(
    config_name: str | None = None,
    test_config: dict[str, Any] | None = None,
) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__, instance_relative_config=True)

    env_name = (config_name or os.getenv("FLASK_CONFIG") or "development").lower()
    config_cls = CONFIG_MAP.get(env_name, DevelopmentConfig)
    app.config.from_object(config_cls)

    if test_config:
        app.config.from_mapping(test_config)

    # Ensure instance and upload directories exist.
    instance_dir = Path(app.instance_path)
    instance_dir.mkdir(parents=True, exist_ok=True)

    upload_dir = Path(app.config.get("UPLOAD_FOLDER") or (instance_dir / "uploads"))
    upload_dir.mkdir(parents=True, exist_ok=True)
    app.config["UPLOAD_FOLDER"] = str(upload_dir)

    app.config["SQLALCHEMY_DATABASE_URI"] = resolve_database_uri(
        instance_dir,
        app.config.get("SQLALCHEMY_DATABASE_URI"),
    )

    # Initialize extensions.
    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    # Register blueprints.
    from .routes.api import api_bp
    from .routes.views import views_bp

    app.register_blueprint(views_bp)
    csrf.exempt(api_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    # Register CLI commands.
    from .cli import register_cli

    register_cli(app)

    # Error handlers.
    @app.errorhandler(404)
    def not_found(_error: Exception) -> tuple[str, int]:
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(_error: Exception) -> tuple[str, int]:
        return render_template("errors/500.html"), 500

    # Ensure tables exist out of the box in development/testing.
    if app.config.get("AUTO_CREATE_DB"):
        with app.app_context():
            from . import models  # noqa: F401

            db.create_all()

    return app
