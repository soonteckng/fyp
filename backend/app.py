"""
Smart Resume Analyser - Flask application entry point.

Run: python app.py
Then visit: http://localhost:5000
"""

from api.routes import api_bp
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

# Allow imports from this folder
sys.path.insert(0, str(Path(__file__).parent))


# Path to frontend folder (sibling of backend/)
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"


def create_app() -> Flask:
    """Application factory."""
    app = Flask(
        __name__,
        static_folder=str(FRONTEND_DIR),
        static_url_path=""
    )

    # Enable CORS for frontend
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    # Register API blueprint
    app.register_blueprint(api_bp)

    # Serve landing page at root
    @app.route("/")
    def index():
        return send_from_directory(str(FRONTEND_DIR), "index.html")

    # Serve dashboard page
    @app.route("/dashboard.html")
    def dashboard():
        return send_from_directory(str(FRONTEND_DIR), "dashboard.html")

    # Serve JavaScript files
    @app.route("/js/<path:filename>")
    def js_files(filename):
        return send_from_directory(str(FRONTEND_DIR / "js"), filename)

    # Serve CSS files (if you add any later)
    @app.route("/css/<path:filename>")
    def css_files(filename):
        return send_from_directory(str(FRONTEND_DIR / "css"), filename)

    # API info endpoint (moved from root)
    @app.route("/api")
    def api_info():
        return jsonify({
            "service": "Smart Resume Analyser API",
            "version": "0.1.0",
            "endpoints": {
                "health": "/api/health",
                "analyze": "/api/analyze (POST with 'file' field)",
            },
        })

    # Larger max upload size (10MB for big PDFs)
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

    return app


if __name__ == "__main__":
    app = create_app()
    print("=" * 60)
    print("Smart Resume Analyser")
    print("=" * 60)
    print("Server starting on http://localhost:5000")
    print()
    print("Open in your browser:")
    print("  http://localhost:5000              <- Landing page")
    print("  http://localhost:5000/api/health   <- Health check")
    print()
    print("Press Ctrl+C to stop the server.")
    print("=" * 60)

    app.run(host="0.0.0.0", port=5000, debug=True)
