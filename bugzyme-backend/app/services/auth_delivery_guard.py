"""Durable, atomic delivery budgets using the existing auth verification table.
Reservations count even on provider failure, timeout or process restart.
"""
import hashlib
import hmac
from datetime import datetime, timedelta
from fastapi import HTTPException
from sqlalchemy import text
from app import models
from app.core.config import settings


def lock_budget(db, channel: str) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": 7329101 if channel == "sms" else 7329102})


def _key(value: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def reserve_delivery(db, channel: str, recipient: str, ip: str):
    now = datetime.utcnow()
    cooldown = settings.SMS_RESEND_COOLDOWN_SECONDS if channel == "sms" else 60
    daily_limit = settings.SMS_DAILY_LIMIT if channel == "sms" else settings.EMAIL_DAILY_LIMIT
    subject, address = _key(recipient), _key(ip)
    purpose, ip_purpose = channel + "_budget", channel + "_ip_budget"
    try:
        lock_budget(db, channel)
        query = db.query(models.AuthVerificationCode)
        attempts = query.filter(models.AuthVerificationCode.purpose == purpose)
        subject_attempts = attempts.filter(models.AuthVerificationCode.identifier == subject)
        last = subject_attempts.order_by(models.AuthVerificationCode.created_at.desc()).first()
        retry = cooldown - int((now - last.created_at).total_seconds()) if last else 0
        if retry > 0:
            raise HTTPException(429, "Please wait before requesting another code.", headers={"Retry-After": str(retry)})
        if (subject_attempts.filter(models.AuthVerificationCode.created_at >= now - timedelta(minutes=10)).count() >= 3
            or query.filter(models.AuthVerificationCode.purpose == ip_purpose,
                            models.AuthVerificationCode.identifier == address,
                            models.AuthVerificationCode.created_at >= now - timedelta(minutes=10)).count() >= 10
            or attempts.filter(models.AuthVerificationCode.created_at >= now - timedelta(days=1)).count() >= daily_limit):
            raise HTTPException(429, "Verification request limit reached. Please try later.", headers={"Retry-After": "600"})
        for identifier, record_purpose in [(subject, purpose), (address, ip_purpose)]:
            db.add(models.AuthVerificationCode(identifier=identifier, purpose=record_purpose,
                   code_hash="delivery-reservation", used=True, attempts=0, created_at=now,
                   expires_at=now + timedelta(days=1)))
        db.commit()
    except Exception:
        db.rollback()
        raise
