"""
SQLAlchemy models for Smart Resume Analyser.

Tables:
  users      - registered accounts
  analyses   - saved analysis results (future phase)
  bookmarks  - saved job matches (future phase)
"""

from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id            = db.Column(db.Integer, primary_key=True)
    email         = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=True)   # None for Google-only accounts
    name          = db.Column(db.String(120), nullable=False)
    created_at    = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    # Google OAuth
    google_id = db.Column(db.String(64), unique=True, nullable=True)

    # Email verification (OTP)
    is_verified    = db.Column(db.Boolean, default=False, nullable=False)
    otp_hash       = db.Column(db.String(255), nullable=True)
    otp_expires_at = db.Column(db.DateTime, nullable=True)
    otp_attempts   = db.Column(db.Integer, default=0, nullable=False)

    analyses  = db.relationship("Analysis",  backref="user", lazy=True, cascade="all, delete-orphan")
    bookmarks = db.relationship("Bookmark",  backref="user", lazy=True, cascade="all, delete-orphan")

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        if not self.password_hash:
            return False  # Google-only account
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            "id": self.id,
            "email": self.email,
            "name": self.name,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Analysis(db.Model):
    __tablename__ = "analyses"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    filename = db.Column(db.String(255))
    ats_score = db.Column(db.Integer)
    predicted_category = db.Column(db.String(120))
    result_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


class Bookmark(db.Model):
    __tablename__ = "bookmarks"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    job_title = db.Column(db.String(255))
    company = db.Column(db.String(255))
    location = db.Column(db.String(255))
    url = db.Column(db.String(1024))
    match_score = db.Column(db.Integer)
    saved_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
