"""
Migration: add Google OAuth + email-OTP columns to users table.

Safe to re-run — exits early if already applied.
Run: cd backend && venv/Scripts/python scripts/migrate_add_auth_fields.py
"""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "resume_platform.db"

con = sqlite3.connect(DB_PATH)
cur = con.execute("PRAGMA table_info(users)")
existing = {r[1] for r in cur.fetchall()}
print("Current columns:", sorted(existing))

if "is_verified" in existing:
    print("Migration already applied — nothing to do.")
    con.close()
    exit(0)

print("Recreating users table with new schema...")

con.execute("""
    CREATE TABLE users_new (
        id              INTEGER PRIMARY KEY,
        email           VARCHAR(255) NOT NULL UNIQUE,
        password_hash   VARCHAR(255),
        name            VARCHAR(120) NOT NULL,
        created_at      DATETIME,
        google_id       VARCHAR(64) UNIQUE,
        is_verified     BOOLEAN NOT NULL DEFAULT 1,
        otp_hash        VARCHAR(255),
        otp_expires_at  DATETIME,
        otp_attempts    INTEGER NOT NULL DEFAULT 0
    )
""")

# Copy existing rows — mark all as verified (they predate OTP)
con.execute("""
    INSERT INTO users_new (id, email, password_hash, name, created_at,
                           is_verified, otp_attempts)
    SELECT id, email, password_hash, name, created_at, 1, 0
    FROM users
""")

n = con.execute("SELECT COUNT(*) FROM users_new").fetchone()[0]
con.execute("DROP TABLE users")
con.execute("ALTER TABLE users_new RENAME TO users")
con.commit()
con.close()

print(f"Done. {n} existing user(s) migrated — all marked is_verified=1.")
