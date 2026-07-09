"""
Google OAuth 2.0 sign-in blueprint.

Routes:
  GET /auth/google           → redirect to Google consent screen
  GET /auth/google/callback  → exchange code, create/link user, login
"""

import sys
from pathlib import Path

from flask import Blueprint, redirect, url_for, current_app
from flask_login import login_user

sys.path.insert(0, str(Path(__file__).parent))
from models import db, User
from utils.oauth_client import oauth

google_bp = Blueprint("google", __name__, url_prefix="/auth")


@google_bp.route("/google")
def google_login():
    google_client = getattr(oauth, "google", None)
    if google_client is None:
        current_app.logger.warning("Google OAuth not configured — GOOGLE_CLIENT_ID/SECRET missing")
        return redirect("/login.html?error=google_not_configured")
    redirect_uri = url_for("google.google_callback", _external=True)
    return google_client.authorize_redirect(redirect_uri)


@google_bp.route("/google/callback")
def google_callback():
    google_client = getattr(oauth, "google", None)
    if google_client is None:
        return redirect("/login.html?error=google_not_configured")

    try:
        token = google_client.authorize_access_token()
    except Exception as exc:
        current_app.logger.error(f"Google token exchange failed: {exc}")
        return redirect("/login.html?error=google_failed")

    info      = token.get("userinfo") or {}
    google_id = info.get("sub")
    email     = (info.get("email") or "").strip().lower()
    name      = info.get("name") or (email.split("@")[0] if email else "User")

    if not google_id or not email:
        return redirect("/login.html?error=google_no_email")

    # Lookup order: by google_id → by email (link) → create new
    user = User.query.filter_by(google_id=google_id).first()
    if user is None:
        user = User.query.filter_by(email=email).first()
        if user:
            user.google_id   = google_id
            user.is_verified = True     # Google already verified the email
        else:
            user = User(
                email=email,
                name=name,
                google_id=google_id,
                is_verified=True,
                password_hash=None,     # Google-only; no local password
            )
            db.session.add(user)

    db.session.commit()
    login_user(user)
    return redirect("/")
