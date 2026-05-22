"""
Smart Resume Analyser - Flask application entry point.

Run: python app.py
Then visit: http://localhost:5000/api/health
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

from flask import Flask, jsonify
from flask_cors import CORS

# Allow imports from this folder
sys.path.insert(0, str(Path(__file__).parent))


def create_app() -> Flask:
    """Application factory."""
    app = Flask(__name__)

    # Enable CORS for frontend (running on different port)
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    # Register API blueprint
    app.register_blueprint(api_bp)

    # Root route - simple welcome
    @app.route("/")
    def root():
        return jsonify({
            "service": "Smart Resume Analyser",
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
    print("Smart Resume Analyser API")
    print("=" * 60)
    print("Server starting on http://localhost:5000")
    print()
    print("Test endpoints:")
    print("  Browser: http://localhost:5000/api/health")
    print("  Browser: http://localhost:5000")
    print()
    print("Upload a resume:")
    print('  curl -X POST -F "file=@data/raw/test_resume2.txt" http://localhost:5000/api/analyze')
    print()
    print("Press Ctrl+C to stop the server.")
    print("=" * 60)

    app.run(host="0.0.0.0", port=5000, debug=True)
