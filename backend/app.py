"""
Smart Resume Analyser - Flask application entry point.

Run: python app.py
Then visit: http://localhost:5000
"""

from api.routes import api_bp
from api.auth_routes import auth_bp
from google_auth import google_bp
from utils.oauth_client import oauth
import sys
import io
from pathlib import Path

# Force UTF-8 output on Windows
if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from flask_login import LoginManager
from werkzeug.middleware.proxy_fix import ProxyFix
from dotenv import load_dotenv
import os

# Allow imports from this folder
sys.path.insert(0, str(Path(__file__).parent))

# Load .env from backend/ folder
load_dotenv(Path(__file__).parent / ".env")

# Path to frontend folder (sibling of backend/)
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

# Absolute path for the SQLite database (inside backend/)
DB_PATH = Path(__file__).parent / "resume_platform.db"


def create_app() -> Flask:
    """Application factory."""
    app = Flask(
        __name__,
        static_folder=str(FRONTEND_DIR),
        static_url_path=""
    )

    # ── Reverse-proxy support (ngrok) ────────────────────────────────
    # ngrok terminates TLS and forwards over http, setting X-Forwarded-Proto
    # and X-Forwarded-Host. Honour them so url_for(_external=True) — used to
    # build the Google OAuth redirect_uri — generates https://<ngrok-host>/...
    # instead of http://, which was causing redirect_uri_mismatch.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

    # ── Config ───────────────────────────────────────────────────────
    app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-in-production")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{DB_PATH}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB upload limit

    # ── Extensions ───────────────────────────────────────────────────
    from models import db, User

    db.init_app(app)

    login_manager = LoginManager()
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # Enable CORS for frontend
    CORS(app, resources={r"/api/*": {"origins": "*"}}, supports_credentials=True)

    # ── Google OAuth ──────────────────────────────────────────────────
    oauth.init_app(app)
    client_id     = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    if client_id and client_secret:
        oauth.register(
            name="google",
            client_id=client_id,
            client_secret=client_secret,
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={"scope": "openid email profile"},
        )
    else:
        print("[WARNING] GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET not set — Google Sign-In disabled")

    # ── Blueprints ────────────────────────────────────────────────────
    app.register_blueprint(api_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(google_bp)

    # ── Create tables ─────────────────────────────────────────────────
    with app.app_context():
        db.create_all()

    # ── Static page routes ────────────────────────────────────────────
    @app.route("/")
    def index():
        return send_from_directory(str(FRONTEND_DIR), "index.html")

    @app.route("/dashboard.html")
    def dashboard():
        return send_from_directory(str(FRONTEND_DIR), "dashboard.html")

    @app.route("/login.html")
    def login_page():
        return send_from_directory(str(FRONTEND_DIR), "login.html")

    @app.route("/register.html")
    def register_page():
        return send_from_directory(str(FRONTEND_DIR), "register.html")

    @app.route("/forgot.html")
    def forgot_page():
        return send_from_directory(str(FRONTEND_DIR), "forgot.html")

    @app.route("/profile")
    @app.route("/profile.html")
    def profile_page():
        return send_from_directory(str(FRONTEND_DIR), "profile.html")

    @app.route("/js/<path:filename>")
    def js_files(filename):
        return send_from_directory(str(FRONTEND_DIR / "js"), filename)

    @app.route("/css/<path:filename>")
    def css_files(filename):
        return send_from_directory(str(FRONTEND_DIR / "css"), filename)

    # ── API info ──────────────────────────────────────────────────────
    @app.route("/api")
    def api_info():
        return jsonify({
            "service": "Smart Resume Analyser API",
            "version": "0.1.0",
            "endpoints": {
                "health": "/api/health",
                "analyze": "/api/analyze (POST with 'file' field)",
                "register": "/api/auth/register (POST)",
                "login": "/api/auth/login (POST)",
                "logout": "/api/auth/logout (POST)",
                "me": "/api/auth/me (GET)",
                "history": "/api/auth/history (GET)",
                "history_detail": "/api/auth/history/<id> (GET)",
            },
        })

    return app


if __name__ == "__main__":
    app = create_app()

    # Debugger/reloader OFF by default so the interactive Werkzeug debugger is
    # never exposed to visitors (it allows arbitrary code execution). Opt in for
    # local dev only with FLASK_DEBUG=1. Normal errors still log to the terminal.
    debug = os.getenv("FLASK_DEBUG", "0") == "1"

    print("=" * 60)
    print("Smart Resume Analyser")
    print("=" * 60)
    print(f"Debug mode: {'ON (local dev only)' if debug else 'OFF (safe for public/ngrok)'}")
    print("Server starting on http://localhost:5000")
    print()
    print("Open in your browser:")
    print("  http://localhost:5000              <- Landing page")
    print("  http://localhost:5000/api/health   <- Health check")
    print()
    print("Press Ctrl+C to stop the server.")
    print("=" * 60)

    app.run(host="0.0.0.0", port=5000, debug=debug)
