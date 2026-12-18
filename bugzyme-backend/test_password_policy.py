import unittest
from pydantic import ValidationError
from app.schemas import UserCreate, PasswordResetVerifyOtpRequest, PasswordResetConfirmLinkRequest


class PasswordPolicyTest(unittest.TestCase):
    def test_registration_and_both_reset_methods_enforce_password_strength(self):
        for password in ("Aa1!aaaa", "short1!", "lowercase1!", "UPPERCASE1!", "MissingNumber!", "MissingSymbol1", "Whitespace1 ", "Aa1!" + "a" * 125):
            for schema, payload in (
                (UserCreate, dict(username="example", email="test@example.com", password=password)),
                (PasswordResetVerifyOtpRequest, dict(email="test@example.com", otp="123456", new_password=password)),
                (PasswordResetConfirmLinkRequest, dict(email="test@example.com", token="t" * 32, new_password=password)),
            ):
                with self.subTest(schema=schema.__name__, password=password):
                    if password == "Aa1!aaaa":
                        schema(**payload)
                    else:
                        with self.assertRaises(ValidationError):
                            schema(**payload)
