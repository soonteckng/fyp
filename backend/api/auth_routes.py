"""
Authentication API routes.

Endpoints:
  POST /api/auth/register       - Create account; sends OTP; does NOT log in yet
  POST /api/auth/verify-otp     - Verify 6-digit code; logs user in on success
  POST /api/auth/resend-otp     - Regenerate + resend OTP (rate-limited: 60 s)
  POST /api/auth/request-reset  - Send a password-reset code (privacy-preserving)
  POST /api/auth/reset-password - Verify reset code + set a new password
  POST /api/auth/login          - Password login (verified accounts only)
  POST /api/auth/logout       - Log out
  GET  /api/auth/me           - Current session user or null
  GET  /api/auth/stats        - Analysis / bookmark counts
  GET    /api/auth/history      - Analysis history list
  GET    /api/auth/history/<id> - Single analysis detail
  DELETE /api/auth/history/<id> - Delete one analysis
  DELETE /api/auth/history      - Clear all analysis history
"""

import json
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Blueprint, request, jsonify
from flask_login import login_user, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash

sys.path.insert(0, str(Path(__file__).parent.parent))
from models import db, User, Analysis, Bookmark

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

_MAX_OTP_ATTEMPTS        = 5
_OTP_TTL_MINUTES         = 10
_RESEND_COOLDOWN_SECONDS = 60


def _generate_otp() -> str:
    """Cryptographically secure 6-digit OTP string."""
    return f"{secrets.randbelow(1_000_000):06d}"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    """SQLite stores naive datetimes; treat them as UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ── Shared OTP machinery (used by registration AND password reset) ─────────────

def _issue_otp(user) -> str:
    """Generate a fresh 6-digit code, store its hash + 10-minute expiry, and reset
    the attempt counter. Returns the plaintext code (which is NEVER logged).
    Reused by register / resend-otp / request-reset."""
    code = _generate_otp()
    user.otp_hash       = generate_password_hash(code)
    user.otp_expires_at = _utc_now() + timedelta(minutes=_OTP_TTL_MINUTES)
    user.otp_attempts   = 0
    return code


def _resend_blocked(user) -> bool:
    """True if a code was issued to this user within the resend cooldown window."""
    if not user.otp_expires_at:
        return False
    issued_at = _ensure_utc(user.otp_expires_at) - timedelta(minutes=_OTP_TTL_MINUTES)
    return _utc_now() - issued_at < timedelta(seconds=_RESEND_COOLDOWN_SECONDS)


def _otp_error(user, code):
    """Validate `code` against the user's stored OTP using the same expiry, lockout
    and attempt-increment rules for every flow. Commits on any state change.
    Returns (payload, status) on failure, or None if the code is valid — in which
    case the caller clears the OTP fields and performs its own success action."""
    if not user.otp_hash or not user.otp_expires_at:
        return {"success": False, "error": "No code found — please request a new one", "need_resend": True}, 400
    if user.otp_attempts >= _MAX_OTP_ATTEMPTS:
        user.otp_hash = user.otp_expires_at = None
        db.session.commit()
        return {"success": False, "error": "Too many failed attempts — please request a new code", "locked": True}, 429
    if _utc_now() > _ensure_utc(user.otp_expires_at):
        user.otp_hash = user.otp_expires_at = None
        db.session.commit()
        return {"success": False, "error": "Code has expired — please request a new one", "expired": True}, 400
    if not check_password_hash(user.otp_hash, code):
        user.otp_attempts += 1
        remaining = _MAX_OTP_ATTEMPTS - user.otp_attempts
        if user.otp_attempts >= _MAX_OTP_ATTEMPTS:
            user.otp_hash = user.otp_expires_at = None
            db.session.commit()
            return {"success": False, "error": "Too many failed attempts — please request a new code", "locked": True}, 429
        db.session.commit()
        return {"success": False, "error": f"Incorrect code — {remaining} attempt(s) remaining"}, 400
    return None


# ── Register ──────────────────────────────────────────────────────────────────

@auth_bp.post("/register")
def register():
    data     = request.get_json(silent=True) or {}
    email    = (data.get("email")    or "").strip().lower()
    password = data.get("password")  or ""
    name     = (data.get("name")     or "").strip()

    if not email or not password or not name:
        return jsonify({"success": False, "error": "email, password and name are required"}), 400
    if len(password) < 6:
        return jsonify({"success": False, "error": "Password must be at least 6 characters"}), 400

    user = User.query.filter_by(email=email).first()
    if user:
        if user.is_verified:
            return jsonify({"success": False, "error": "An account with that email already exists"}), 409
        # Unverified account — allow re-sending OTP
    else:
        user = User(email=email, name=name)
        user.set_password(password)
        db.session.add(user)

    code = _issue_otp(user)  # never logged
    user.is_verified = False
    db.session.commit()

    try:
        from utils.mailer import send_otp_email
        send_otp_email(email, code)
    except Exception as exc:
        print(f"[auth] OTP email failed for {email}: {type(exc).__name__}: {exc}")
        return jsonify({"success": False, "error": "Failed to send verification email — check MAIL_USERNAME / MAIL_APP_PASSWORD in .env"}), 500

    return jsonify({"success": True, "pending_verification": True, "email": email}), 201


# ── Verify OTP ────────────────────────────────────────────────────────────────

@auth_bp.post("/verify-otp")
def verify_otp():
    data  = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    code  = (data.get("code")  or "").strip()

    if not email or not code:
        return jsonify({"success": False, "error": "email and code are required"}), 400

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({"success": False, "error": "No account found for this email"}), 404
    if user.is_verified:
        return jsonify({"success": False, "error": "Account is already verified — please sign in"}), 400

    err = _otp_error(user, code)
    if err:
        return jsonify(err[0]), err[1]

    user.is_verified    = True
    user.otp_hash       = None
    user.otp_expires_at = None
    user.otp_attempts   = 0
    db.session.commit()

    login_user(user)
    return jsonify({"success": True, "user": user.to_dict()})


# ── Resend OTP ────────────────────────────────────────────────────────────────

@auth_bp.post("/resend-otp")
def resend_otp():
    data  = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()

    if not email:
        return jsonify({"success": False, "error": "email is required"}), 400

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({"success": False, "error": "No account found for this email"}), 404
    if user.is_verified:
        return jsonify({"success": False, "error": "Account is already verified"}), 400

    if _resend_blocked(user):
        return jsonify({"success": False, "error": "Please wait before requesting another code", "rate_limited": True}), 429

    code = _issue_otp(user)
    db.session.commit()

    try:
        from utils.mailer import send_otp_email
        send_otp_email(email, code)
    except Exception as exc:
        print(f"[auth] Resend OTP email failed for {email}: {type(exc).__name__}: {exc}")
        return jsonify({"success": False, "error": "Failed to send email — check mail config"}), 500

    return jsonify({"success": True, "message": "New code sent"})


# ── Password reset ──────────────────────────────────────────────────────────────

_RESET_GENERIC_MSG = "If an account exists for that email, a reset code has been sent."


@auth_bp.post("/request-reset")
def request_reset():
    """Send a password-reset code. Privacy-preserving: the response is identical
    whether or not the email is registered — EXCEPT for Google-only accounts,
    which (by design) get told to sign in with Google instead."""
    data  = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    if not email:
        return jsonify({"success": False, "error": "email is required"}), 400

    user = User.query.filter_by(email=email).first()

    # Google-only account (no local password) — don't send a code; point them to
    # Google. This is the one branch that reveals the account exists, per spec.
    if user and user.password_hash is None:
        return jsonify({
            "success": True,
            "google_account": True,
            "message": "This account was created with Google. Please sign in with Google.",
        }), 200

    # Only issue a code for a real, verified, password-based account. In every
    # other case fall through to the same generic message so account existence is
    # never revealed. Unverified accounts are intentionally excluded: a reset code
    # must never overwrite a pending *registration* code — the two flows share the
    # OTP fields but are mutually exclusive on is_verified.
    if user and user.is_verified and user.password_hash is not None:
        # Silent throttle (no distinct 429 that would leak existence via status).
        if not _resend_blocked(user):
            code = _issue_otp(user)  # never logged
            db.session.commit()
            try:
                from utils.mailer import send_reset_email
                send_reset_email(email, code)
            except Exception as exc:
                print(f"[auth] Reset email failed for {email}: {type(exc).__name__}: {exc}")
                # Clear the code we can't deliver; surface the (server-side) mail error.
                user.otp_hash = user.otp_expires_at = None
                db.session.commit()
                return jsonify({"success": False, "error": "Failed to send email — check mail config"}), 500

    return jsonify({"success": True, "message": _RESET_GENERIC_MSG}), 200


@auth_bp.post("/reset-password")
def reset_password():
    """Verify a reset code and set a new password in one atomic step. The code is
    invalidated on success so it can't be reused."""
    data     = request.get_json(silent=True) or {}
    email    = (data.get("email")    or "").strip().lower()
    code     = (data.get("code")     or "").strip()
    password = data.get("password")  or ""

    if not email or not code or not password:
        return jsonify({"success": False, "error": "email, code and new password are required"}), 400
    if len(password) < 6:
        return jsonify({"success": False, "error": "Password must be at least 6 characters"}), 400

    user = User.query.filter_by(email=email).first()
    # Only a verified, password-based account can have an active reset code. For
    # anything else respond as if the code were simply invalid — don't reveal state.
    if not user or user.password_hash is None or not user.is_verified:
        return jsonify({"success": False, "error": "Invalid or expired reset code — please request a new one"}), 400

    err = _otp_error(user, code)
    if err:
        return jsonify(err[0]), err[1]

    # Code valid — set the new password (never logged) and invalidate the code.
    user.set_password(password)
    user.otp_hash       = None
    user.otp_expires_at = None
    user.otp_attempts   = 0
    db.session.commit()

    return jsonify({"success": True, "message": "Password updated — you can now sign in."})


# ── Login ─────────────────────────────────────────────────────────────────────

@auth_bp.post("/login")
def login():
    data     = request.get_json(silent=True) or {}
    email    = (data.get("email")    or "").strip().lower()
    password = data.get("password")  or ""

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return jsonify({"success": False, "error": "Invalid email or password"}), 401

    if not user.is_verified:
        return jsonify({"success": False, "error": "Please verify your email first", "pending_verification": True}), 403

    login_user(user)
    return jsonify({"success": True, "user": user.to_dict()})


# ── Logout / Me ───────────────────────────────────────────────────────────────

@auth_bp.post("/logout")
def logout():
    logout_user()
    return jsonify({"success": True})


@auth_bp.get("/me")
def me():
    if current_user.is_authenticated:
        return jsonify({"user": current_user.to_dict()})
    return jsonify({"user": None})


# ── Stats / History ───────────────────────────────────────────────────────────

@auth_bp.get("/stats")
def stats():
    if not current_user.is_authenticated:
        return jsonify({"error": "Authentication required"}), 401
    total     = Analysis.query.filter_by(user_id=current_user.id).count()
    best      = db.session.query(db.func.max(Analysis.ats_score)).filter_by(user_id=current_user.id).scalar() or 0
    bookmarks = Bookmark.query.filter_by(user_id=current_user.id).count()
    return jsonify({"total_analyses": total, "best_score": best, "saved_jobs_count": bookmarks})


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
            "id":                 r.id,
            "filename":           r.filename,
            "ats_score":          r.ats_score,
            "predicted_category": r.predicted_category,
            "created_at":         r.created_at.isoformat() if r.created_at else None,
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


@auth_bp.delete("/history/<int:analysis_id>")
def history_delete(analysis_id):
    if not current_user.is_authenticated:
        return jsonify({"error": "Authentication required"}), 401
    row = Analysis.query.get(analysis_id)
    if row is None or row.user_id != current_user.id:
        return jsonify({"error": "Not found"}), 404
    db.session.delete(row)
    db.session.commit()
    return jsonify({"success": True})


@auth_bp.delete("/history")
def history_clear():
    if not current_user.is_authenticated:
        return jsonify({"error": "Authentication required"}), 401
    n = Analysis.query.filter_by(user_id=current_user.id).delete()
    db.session.commit()
    return jsonify({"success": True, "deleted": n})
