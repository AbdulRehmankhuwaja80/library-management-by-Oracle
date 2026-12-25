"""Flask application factory for the Library Management System."""

import atexit
from flask import Flask, render_template, session, request, flash, redirect, url_for
import oracledb
from flask_wtf.csrf import CSRFProtect
from app.config import Config
from app.database import DatabaseConfigurationError, DatabaseConnectionError, close_pool

csrf = CSRFProtect()


def create_app(config_class=Config):
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    csrf.init_app(app)

    # Public entry and login forms work before setup. Data workflows lazily open
    # the Oracle pool through get_pool(); there is no fallback database.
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
        return render_template("home.html")

    @app.before_request
    def refresh_account():
        if request.endpoint in ("static", "index", "auth.logout", "admin.logout") or request.endpoint is None:
            return
        from app.database import fetch_one
        from app.services.reservation_service import expire_holds
        if session.get("role") == "admin":
            account = fetch_one("SELECT IS_ACTIVE, ADMIN_ROLE FROM ADMINS WHERE ADMIN_ID = :id", {"id": session.get("admin_id")})
            if not account or not account["is_active"]:
                session.clear()
                flash("Your staff account is inactive. Please contact the library.", "warning")
                return redirect(url_for("index"))
            session["admin_role"] = account["admin_role"]
        elif session.get("role") == "user":
            account = fetch_one("SELECT ACCOUNT_STATUS FROM USERS WHERE USER_ID = :id", {"id": session.get("user_id")})
            if not account or account["account_status"] != "Active":
                session.clear()
                flash("Your member account is inactive. Please contact the library.", "warning")
                return redirect(url_for("index"))
        if session.get('role') in ('user', 'admin') and request.blueprint in ("user", "admin") and request.endpoint not in ("admin.login", "admin.logout"):
            expire_holds()

    @app.context_processor
    def shared_navigation():
        from app.auth.decorators import staff_can
        return {"staff_can": staff_can}

    @app.errorhandler(DatabaseConfigurationError)
    @app.errorhandler(DatabaseConnectionError)
    @app.errorhandler(oracledb.Error)
    def database_error(err):
        app.logger.exception("Database request failed: %s", err)
        return render_template("errors/unavailable.html"), 503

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
