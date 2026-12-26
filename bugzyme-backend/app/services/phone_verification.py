"""Local abuse controls around Twilio-managed verification, with one-time approval."""
from datetime import datetime, timedelta
from fastapi import HTTPException
from app import models
from app.core.config import settings
from app.services import sms_service
from app.services.auth_delivery_guard import reserve_delivery, lock_budget


def require_enabled(phone: str, intent: str):
    if not sms_service.is_flow_enabled(intent):
        raise HTTPException(503, "SMS verification is temporarily unavailable.")
    if not sms_service.is_recipient_allowed(phone):
        raise HTTPException(403, "SMS is available only to authorized test recipients.")


def start(db, phone: str, intent: str, ip: str):
    require_enabled(phone, intent)
    reserve_delivery(db, "sms", phone, ip)
    now = datetime.utcnow()
    purpose = "twilio_verify_" + intent
    # Reserve before networking. Never refund budget or retry uncertain delivery.
    lock_budget(db, "sms")
    db.query(models.AuthVerificationCode).filter(
        models.AuthVerificationCode.identifier == phone,
        models.AuthVerificationCode.purpose.in_(["twilio_verify_login", "twilio_verify_register"]),
        models.AuthVerificationCode.used.is_(False),
    ).update({"used": True}, synchronize_session=False)
    record = models.AuthVerificationCode(identifier=phone, purpose=purpose, code_hash="pending",
        used=False, attempts=0, created_at=now, expires_at=now + timedelta(minutes=10))
    db.add(record)
    db.commit()
    record_id = record.id
    try:
        sid = sms_service.start_verification(phone)
        record = db.query(models.AuthVerificationCode).filter_by(id=record_id).one()
        record.code_hash = sid  # Provider challenge SID, never a locally generated OTP.
        db.commit()
    except sms_service.SMSProviderError as exc:
        db.rollback()
        record = db.query(models.AuthVerificationCode).filter_by(id=record_id).one()
        record.used = True
        db.commit()
        raise HTTPException(429 if exc.rate_limited else 503,
            "SMS verification is temporarily unavailable.",
            headers={"Retry-After": str(settings.SMS_RESEND_COOLDOWN_SECONDS)}) from None


def check(db, phone: str, code: str, intent: str) -> bool:
    require_enabled(phone, intent)
    try:
        lock_budget(db, "sms")
        record = db.query(models.AuthVerificationCode).filter(
            models.AuthVerificationCode.identifier == phone,
            models.AuthVerificationCode.purpose == "twilio_verify_" + intent,
            models.AuthVerificationCode.used.is_(False),
            models.AuthVerificationCode.expires_at > datetime.utcnow(),
        ).order_by(models.AuthVerificationCode.id.desc()).with_for_update().first()
        if not record or record.attempts >= 5 or not record.code_hash.startswith("VE"):
            db.rollback()
            return False
        record.attempts += 1
        try:
            approved = sms_service.check_verification(phone, code, record.code_hash)
        except sms_service.SMSProviderError as exc:
            if record.attempts >= 5:
                record.used = True
            db.commit()
            raise HTTPException(429 if exc.rate_limited else 503, "SMS verification is temporarily unavailable.") from None
        record.used = approved or record.attempts >= 5
        db.commit()
        return approved
    except Exception:
        db.rollback()
        raise
