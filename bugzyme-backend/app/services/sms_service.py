"""Twilio Verify HTTPS adapter. Never generates or stores an SMS OTP."""
from __future__ import annotations
import base64
import json
import re
import urllib.parse
import urllib.request
import urllib.error
from app.core.config import settings


class SMSProviderError(RuntimeError):
    def __init__(self, rate_limited: bool = False):
        super().__init__("SMS verification is temporarily unavailable.")
        self.rate_limited = rate_limited


def is_sms_configured() -> bool:
    return bool(settings.SMS_PROVIDER == "twilio_verify" and settings.SMS_ENABLED
                and settings.SMS_TRIAL_CONFIRMED
                and re.fullmatch(r"AC[0-9a-fA-F]{32}", settings.TWILIO_ACCOUNT_SID)
                and settings.TWILIO_AUTH_TOKEN
                and re.fullmatch(r"VA[0-9a-fA-F]{32}", settings.TWILIO_VERIFY_SERVICE_SID))


def is_recipient_allowed(phone: str) -> bool:
    return phone in {value.strip() for value in settings.SMS_ALLOWED_RECIPIENTS.split(",") if value.strip()}


def is_flow_enabled(intent: str) -> bool:
    return is_sms_configured() and (
        settings.SMS_REGISTRATION_ENABLED if intent == "register" else settings.SMS_LOGIN_ENABLED
    )


def _request(resource: str, payload: dict) -> dict:
    if not is_sms_configured():
        raise SMSProviderError()
    credentials = base64.b64encode(f"{settings.TWILIO_ACCOUNT_SID}:{settings.TWILIO_AUTH_TOKEN}".encode()).decode()
    request = urllib.request.Request(
        f"https://verify.twilio.com/v2/Services/{settings.TWILIO_VERIFY_SERVICE_SID}/{resource}",
        data=urllib.parse.urlencode(payload).encode(), method="POST",
        headers={"Authorization": "Basic " + credentials, "Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        # Expired, consumed or unknown verification: never authenticate it.
        if resource == "VerificationCheck" and exc.code == 404:
            return {"status": "expired"}
        raise SMSProviderError(rate_limited=exc.code == 429) from None
    except Exception:
        raise SMSProviderError() from None


def start_verification(phone: str) -> str:
    if not is_recipient_allowed(phone):
        raise SMSProviderError()
    result = _request("Verifications", {"To": phone, "Channel": "sms"})
    sid = result.get("sid", "")
    if result.get("status") != "pending" or not re.fullmatch(r"VE[0-9a-fA-F]{32}", sid):
        raise SMSProviderError()
    return sid


def check_verification(phone: str, code: str, verification_sid: str) -> bool:
    if not is_recipient_allowed(phone):
        raise SMSProviderError()
    result = _request("VerificationCheck", {"VerificationSid": verification_sid, "Code": code})
    return result.get("status") == "approved" and result.get("valid") is True
