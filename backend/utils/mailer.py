"""
Gmail SMTP mailer for OTP delivery.
Uses MAIL_USERNAME + MAIL_APP_PASSWORD from .env (Gmail App Password, not login password).
"""

import os
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")


def _send_email(to_email: str, subject: str, plain: str, html: str) -> None:
    """Shared Gmail SMTP delivery. Raises RuntimeError if credentials are missing,
    or smtplib exceptions on failure. Codes are passed in already-rendered — this
    function never logs its arguments."""
    username = os.getenv("MAIL_USERNAME", "")
    app_password = os.getenv("MAIL_APP_PASSWORD", "")

    if not username or not app_password or username == "your_gmail@gmail.com":
        raise RuntimeError(
            "MAIL_USERNAME / MAIL_APP_PASSWORD not configured in backend/.env"
        )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = username
    msg["To"] = to_email
    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(html, "html"))

    ctx = ssl.create_default_context()
    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.ehlo()
        server.starttls(context=ctx)
        server.login(username, app_password)
        server.sendmail(username, to_email, msg.as_string())


def _code_email_html(heading: str, intro: str, code: str) -> str:
    """Shared branded HTML shell for a 6-digit code email."""
    return f"""
<div style="font-family:Inter,Arial,sans-serif;max-width:480px;margin:0 auto;padding:32px 24px;background:#f8fafc;border-radius:16px;">
  <div style="background:#2563eb;border-radius:12px;padding:20px;text-align:center;margin-bottom:24px;">
    <span style="color:#fff;font-size:18px;font-weight:700;">Smart Resume Analyser</span>
  </div>
  <h2 style="color:#0f172a;font-size:20px;margin:0 0 8px;">{heading}</h2>
  <p style="color:#475569;font-size:14px;margin:0 0 24px;">{intro} It expires in <strong>10 minutes</strong>.</p>
  <div style="background:#fff;border:2px solid #e2e8f0;border-radius:12px;padding:24px;text-align:center;margin-bottom:24px;">
    <span style="font-size:36px;font-weight:800;letter-spacing:12px;color:#2563eb;font-family:monospace;">{code}</span>
  </div>
  <p style="color:#94a3b8;font-size:12px;margin:0;">If you didn't request this, you can safely ignore it.</p>
</div>
"""


def send_otp_email(to_email: str, code: str) -> None:
    """
    Send a 6-digit registration verification OTP to to_email via Gmail SMTP.
    The code is never logged.
    Raises RuntimeError if credentials are missing, or smtplib exceptions on failure.
    """
    plain = (
        f"Your Smart Resume Analyser verification code is:\n\n"
        f"  {code}\n\n"
        f"This code expires in 10 minutes.\n"
        f"If you did not create an account, you can safely ignore this email."
    )
    html = _code_email_html(
        "Verify your email",
        "Use the code below to complete your registration.",
        code,
    )
    _send_email(to_email, "Your Smart Resume Analyser verification code", plain, html)


def send_reset_email(to_email: str, code: str) -> None:
    """
    Send a 6-digit password-reset code to to_email via Gmail SMTP.
    The code is never logged.
    Raises RuntimeError if credentials are missing, or smtplib exceptions on failure.
    """
    plain = (
        f"Your Smart Resume Analyser password reset code is:\n\n"
        f"  {code}\n\n"
        f"This code expires in 10 minutes.\n"
        f"If you did not request a password reset, you can safely ignore this email."
    )
    html = _code_email_html(
        "Reset your password",
        "Use the code below to set a new password.",
        code,
    )
    _send_email(to_email, "Your Smart Resume Analyser password reset code", plain, html)
