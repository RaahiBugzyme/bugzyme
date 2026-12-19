"""
Email delivery service for verification OTPs and secure password-reset links.

Strict Security:
- Never logs OTP codes or reset tokens to stdout/logs.
- Uses Brevo transactional email over HTTPS only.
- Fails securely when configuration is missing or transmission fails.
- Never falls back to logging codes in logs when unconfigured.
"""
from __future__ import annotations

import logging
import json
import urllib.request
import urllib.error
from typing import Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

# Testing hook for unit and integration testing without network
_mock_deliveries: list[dict] = []
_mock_mode: bool = False


def enable_mock_delivery(enabled: bool = True) -> None:
    """Toggle mock delivery mode for testing."""
    global _mock_mode
    if enabled and settings.PRODUCTION_MODE:
        raise RuntimeError("Mock email delivery is forbidden in production.")
    _mock_mode = enabled
    if not enabled:
        _mock_deliveries.clear()


def get_mock_deliveries() -> list[dict]:
    """Retrieve captured mock email deliveries for test assertions."""
    return list(_mock_deliveries)


def clear_mock_deliveries() -> None:
    """Clear captured mock deliveries."""
    _mock_deliveries.clear()


def is_email_configured() -> bool:
    """Check Brevo HTTPS configuration; no SMTP fallback."""
    if _mock_mode:
        return True
    return bool(settings.EMAIL_ENABLED and settings.EMAIL_PROVIDER == "brevo"
                and settings.BREVO_API_KEY.strip() and settings.BREVO_FROM_EMAIL.strip())


def send_password_reset_otp_email(recipient_email: str, otp_code: str) -> None:
    """
    Send a 6-digit OTP code to the recipient's email address for password recovery.
    Does not log the OTP code.
    """
    if not is_email_configured():
        raise RuntimeError(
            "Email delivery is unavailable."
        )

    subject = "Your MaiBee Password Reset Code"
    text_content = (
        f"Hello,\n\n"
        f"We received a request to reset your password for your MaiBee account.\n\n"
        f"Your 6-digit verification code is:\n"
        f"{otp_code}\n\n"
        f"This code will expire in 10 minutes.\n\n"
        f"If you did not request this password reset, please ignore this email.\n\n"
        f"— The MaiBee Team"
    )

    html_content = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #0d0a1a; color: #ffffff; margin: 0; padding: 24px; }}
    .container {{ max-width: 500px; margin: 0 auto; background: rgba(255, 255, 255, 0.05); border: 1px solid rgba(168, 85, 247, 0.3); border-radius: 16px; padding: 32px; }}
    .header {{ font-size: 24px; font-weight: 700; color: #a855f7; margin-bottom: 12px; }}
    .code-box {{ display: inline-block; font-size: 32px; font-weight: 800; letter-spacing: 6px; padding: 14px 28px; background: rgba(168, 85, 247, 0.15); border: 1px solid rgba(168, 85, 247, 0.4); border-radius: 12px; color: #ec4899; margin: 20px 0; }}
    .footer {{ font-size: 13px; color: rgba(255, 255, 255, 0.6); margin-top: 24px; line-height: 1.5; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">MaiBee ✨</div>
    <p>We received a request to reset your password.</p>
    <p>Your one-time 6-digit verification code is:</p>
    <div class="code-box">{otp_code}</div>
    <p>This code expires in <strong>10 minutes</strong>.</p>
    <p class="footer">If you did not request a password reset, you can safely ignore this email.</p>
  </div>
</body>
</html>"""

    _send_email(recipient_email, subject, text_content, html_content)


def send_password_reset_link_email(recipient_email: str, reset_url: str) -> None:
    """
    Send a secure password-reset link to the recipient's email address.
    Does not log the reset token or URL.
    """
    if not is_email_configured():
        raise RuntimeError(
            "Email delivery is unavailable."
        )

    subject = "Reset Your MaiBee Password"
    text_content = (
        f"Hello,\n\n"
        f"We received a request to reset your password for your MaiBee account.\n\n"
        f"Click the link below to set a new password:\n"
        f"{reset_url}\n\n"
        f"This link will expire in 1 hour and can only be used once.\n\n"
        f"If you did not request this, please ignore this email.\n\n"
        f"— The MaiBee Team"
    )

    html_content = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #0d0a1a; color: #ffffff; margin: 0; padding: 24px; }}
    .container {{ max-width: 500px; margin: 0 auto; background: rgba(255, 255, 255, 0.05); border: 1px solid rgba(168, 85, 247, 0.3); border-radius: 16px; padding: 32px; }}
    .header {{ font-size: 24px; font-weight: 700; color: #a855f7; margin-bottom: 12px; }}
    .button {{ display: inline-block; font-size: 16px; font-weight: 600; padding: 14px 28px; background: linear-gradient(135deg, #a855f7, #ec4899); border-radius: 999px; color: #ffffff; text-decoration: none; margin: 20px 0; }}
    .footer {{ font-size: 13px; color: rgba(255, 255, 255, 0.6); margin-top: 24px; line-height: 1.5; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">MaiBee ✨</div>
    <p>We received a request to reset your password.</p>
    <p>Click the button below to choose a new password:</p>
    <p><a class="button" href="{reset_url}">Reset Password</a></p>
    <p>This link expires in <strong>1 hour</strong> and can only be used once.</p>
    <p class="footer">If you did not request a password reset, you can safely ignore this email.</p>
  </div>
</body>
</html>"""

    _send_email(recipient_email, subject, text_content, html_content)


def _send_email(to_email: str, subject: str, text_content: str, html_content: Optional[str] = None) -> None:
    if _mock_mode:
        _mock_deliveries.append({
            "to": to_email,
            "subject": subject,
            "text": text_content,
            "html": html_content,
        })
        logger.info("Mock email recorded for recipient domain: %s", to_email.split("@")[-1])
        return

    if not is_email_configured():
        raise RuntimeError("Email delivery is unavailable.")
    payload = {
        "sender": {"email": settings.BREVO_FROM_EMAIL, "name": settings.BREVO_FROM_NAME},
        "to": [{"email": to_email}], "subject": subject, "textContent": text_content,
    }
    if html_content:
        payload["htmlContent"] = html_content
    request = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"api-key": settings.BREVO_API_KEY, "Content-Type": "application/json", "Accept": "application/json"},
    )
    # No automatic retries: a timeout may occur after the provider accepted a send.
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            if response.status != 201:
                raise RuntimeError("Email delivery is unavailable.")
    except Exception:
        # Provider bodies can contain recipient addresses and credentials.
        logger.warning("Brevo transactional email request failed")
        raise RuntimeError("Email delivery is unavailable.") from None


def send_email_verification_otp(recipient_email: str, otp_code: str) -> None:
    _send_email(recipient_email, "Verify your MaiBee email",
                f"Your MaiBee email verification code is {otp_code}. It expires in 10 minutes. Do not share it.")


def send_login_otp_email(recipient_email: str, otp_code: str) -> None:
    _send_email(recipient_email, "Your MaiBee sign-in code",
                f"Your MaiBee sign-in code is {otp_code}. It expires in 10 minutes. Do not share it.")
