"""
Authentication API routes.

Endpoints:
  POST /api/auth/register  - Create a new account
  POST /api/auth/login     - Log in
  POST /api/auth/logout    - Log out
  GET  /api/auth/me        - Return current session user (or null)
"""

import json
import sys
from pathlib import Path

from flask import Blueprint, request, jsonify
from flask_login import login_user, logout_user, current_user

sys.path.insert(0, str(Path(__file__).parent.parent))
from models import db, User, Analysis, Bookmark

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    name = (data.get("name") or "").strip()

    if not email or not password or not name:
        return jsonify({"success": False, "error": "email, password and name are required"}), 400
    if len(password) < 6:
        return jsonify({"success": False, "error": "Password must be at least 6 characters"}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"success": False, "error": "An account with that email already exists"}), 409

    user = User(email=email, name=name)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    login_user(user)
    return jsonify({"success": True, "user": user.to_dict()}), 201


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return jsonify({"success": False, "error": "Invalid email or password"}), 401

    login_user(user)
    return jsonify({"success": True, "user": user.to_dict()})


@auth_bp.post("/logout")
def logout():
    logout_user()
    return jsonify({"success": True})


@auth_bp.get("/me")
def me():
    if current_user.is_authenticated:
        return jsonify({"user": current_user.to_dict()})
    return jsonify({"user": None})


@auth_bp.get("/stats")
def stats():
    if not current_user.is_authenticated:
        return jsonify({"error": "Authentication required"}), 401
    total = Analysis.query.filter_by(user_id=current_user.id).count()
    best = db.session.query(db.func.max(Analysis.ats_score)).filter_by(user_id=current_user.id).scalar() or 0
    bookmarks = Bookmark.query.filter_by(user_id=current_user.id).count()
    return jsonify({
        "total_analyses": total,
        "best_score": best,
        "saved_jobs_count": bookmarks,
    })


@auth_bp.get("/history")
def history():
    if not current_user.is_authenticated:
        return jsonify({"error": "Authentication required"}), 401
    rows = (
        Analysis.query
        .filter_by(user_id=current_user.id)
        .order_by(Analysis.created_at.desc())
        .all()
    )
    return jsonify([
        {
            "id": r.id,
            "filename": r.filename,
            "ats_score": r.ats_score,
            "predicted_category": r.predicted_category,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ])


@auth_bp.get("/history/<int:analysis_id>")
def history_detail(analysis_id):
    if not current_user.is_authenticated:
        return jsonify({"error": "Authentication required"}), 401
    row = Analysis.query.get(analysis_id)
    if row is None or row.user_id != current_user.id:
        return jsonify({"error": "Not found"}), 404
    try:
        result = json.loads(row.result_json)
    except Exception:
        return jsonify({"error": "Stored result is corrupt"}), 500
    return jsonify(result)
