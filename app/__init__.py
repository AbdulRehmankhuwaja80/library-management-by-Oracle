"""Flask application factory for the Library Management System."""

import atexit
from flask import Flask, redirect, render_template, session, url_for
from flask_wtf.csrf import CSRFProtect
from app.config import Config
from app.database import DatabaseConfigurationError, DatabaseConnectionError, close_pool, init_pool

csrf = CSRFProtect()


def create_app(config_class=Config):
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    csrf.init_app(app)

    # Initialize Oracle Database 19c connection pool (no fallback database allowed)
    try:
        init_pool(app)
    except (DatabaseConfigurationError, DatabaseConnectionError) as exc:
        app.logger.error("Oracle Database initialization failed: %s", exc)
        raise

    atexit.register(close_pool)

    # Register modular blueprints
    from app.auth.routes import auth_bp
    from app.user.routes import user_bp
    from app.admin.routes import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(admin_bp)

    @app.route("/")
    def index():
        if session.get("role") == "admin" and session.get("admin_id"):
            return redirect(url_for("admin.dashboard"))
        if session.get("role") == "user" and session.get("user_id"):
            return redirect(url_for("user.dashboard"))
        return redirect(url_for("auth.login"))

    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(err):
        app.logger.exception("Internal server error: %s", err)
        return render_template("errors/500.html"), 500

    return app
