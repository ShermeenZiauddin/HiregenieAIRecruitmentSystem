from flask import Flask, render_template
from .extensions import mongo_client, init_mongo
from config.settings import Config
import os, base64

# Absolute path to the project root (the folder containing app/, config/, etc.)
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _abs(p: str) -> str:
    """Resolve a path relative to the project root."""
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(_PROJECT_ROOT, p))

def _write_secret_file(env_var: str, filepath: str):
    """
    Read a base64-encoded secret from an env var and write it to filepath.
    filepath is resolved relative to the project root so it always lands
    in the same place regardless of the process CWD (important on HuggingFace).
    """
    value = os.getenv(env_var)
    abs_path = _abs(filepath)
    if value and not os.path.exists(abs_path):
        try:
            parent = os.path.dirname(abs_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(abs_path, "wb") as f:
                f.write(base64.b64decode(value))
            print(f"[startup] wrote {abs_path} from env var {env_var}")
        except Exception as e:
            print(f"[startup] failed to write {abs_path} from {env_var}: {e}")

# Hardcoded filename — this is what views.py and interview_service.py look for.
# On HuggingFace the file doesn't exist on disk, so we write it at startup from
# the base64 env var GOOGLE_CLIENT_SECRET_JSON (set in your HF Space secrets).
CLIENT_SECRET_FILENAME = "client_secret.json"

def create_app(config_class=Config):
    # Write Google client_secret.json from the base64 env var at startup.
    # GOOGLE_CLIENT_SECRET_JSON  = base64-encoded content of client_secret.json
    #                              (this is the key you already have in HF secrets)
    # GOOGLE_CREDENTIALS_JSON    = base64-encoded content of credentials.json (optional)
    _write_secret_file("GOOGLE_CLIENT_SECRET_JSON", CLIENT_SECRET_FILENAME)
    _write_secret_file("GOOGLE_CREDENTIALS_JSON",   "credentials.json")
    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.config.from_object(config_class)

    init_mongo(app)

    from .routes.auth import auth_bp
    from .routes.jd import jd_bp
    from .routes.candidates import candidates_bp
    from .routes.views import views_bp
    from .routes.chat import chat_bp
    from .routes.interviews import interviews_bp
    from .routes.notifications import notifications_bp
    from .routes.superadmin import superadmin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(jd_bp)
    app.register_blueprint(candidates_bp)
    app.register_blueprint(views_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(interviews_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(superadmin_bp)

    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html", title="Page Not Found"), 404

    @app.errorhandler(500)
    def server_error(e):
        return render_template("errors/500.html", title="Server Error", error=str(e)), 500

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("errors/404.html", title="Access Denied"), 403

    # ── Weekly report scheduler (fires every Monday 08:00) ──────────────────
    import os
    if not app.debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        # Only start once (avoids double-start in Flask debug reloader)
        from app.services.report_scheduler import start_weekly_report_scheduler, start_ai_monitor_scheduler
        start_weekly_report_scheduler(app)
        start_ai_monitor_scheduler(app)

    return app