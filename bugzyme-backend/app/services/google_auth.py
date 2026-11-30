"""
Google OAuth 2.0 & OpenID Connect Authentication Service.

Implements secure OpenID Connect Sign-In with Google ("Continue with Google"):
- Standard Authorization Code flow with RFC 7636 PKCE (S256).
- Cryptographic state parameter validation for CSRF defense.
- Scopes strictly limited to identity: 'openid', 'email', 'profile'.
- Never requests Google Data Portability or YouTube activity scopes during login.
- Official Google ID Token signature, audience, issuer, expiration, and verified-email validation.
- Single-use exchange tickets preventing access tokens from ever appearing in URLs.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests

from app.core.config import settings

logger = logging.getLogger(__name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"

# Scopes strictly limited to user authentication and identity
GOOGLE_SIGNIN_SCOPES = ["openid", "email", "profile"]

# Thread-safe OAuth state cache with persistent storage resilient to Uvicorn reloads.
_STATE_LOCK = threading.Lock()
_ACTIVE_STATES: Dict[str, Dict[str, Any]] = {}
STATE_TTL_SECONDS = 600


def _get_storage_db_path() -> Optional[Path]:
    """Return path to persistent SQLite store for OAuth states."""
    try:
        configured = getattr(settings, "ATTACHMENT_STORAGE_DIR", "storage/attachments")
        storage_root = Path(configured).parent
        storage_root.mkdir(parents=True, exist_ok=True)
        return storage_root / "oauth_states.sqlite3"
    except Exception:
        return None


def _init_sqlite_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS oauth_states (
            state_hash TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            expires_at REAL NOT NULL,
            created_at REAL NOT NULL
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS ix_oauth_states_expires ON oauth_states(expires_at)
    """)


def _clean_expired_states() -> None:
    now = time.time()
    expired = [s for s, data in _ACTIVE_STATES.items() if data.get("expires_at", 0) < now]
    for s in expired:
        _ACTIVE_STATES.pop(s, None)

    db_path = _get_storage_db_path()
    if db_path and db_path.exists():
        try:
            with sqlite3.connect(db_path, timeout=5.0) as conn:
                _init_sqlite_table(conn)
                conn.execute("DELETE FROM oauth_states WHERE expires_at < ?", (now,))
                conn.commit()
        except Exception as exc:
            logger.debug("Failed cleaning expired SQLite states: %s", exc)


def save_oauth_state(
    state: str,
    code_verifier: str,
    redirect_uri: str,
    user_id: Optional[str] = None,
) -> None:
    now = time.time()
    expires_at = now + STATE_TTL_SECONDS
    state_payload = {
        "code_verifier": code_verifier,
        "redirect_uri": redirect_uri,
        "user_id": user_id,
        "expires_at": expires_at,
    }

    with _STATE_LOCK:
        _clean_expired_states()
        _ACTIVE_STATES[state] = state_payload

        db_path = _get_storage_db_path()
        if db_path:
            try:
                state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
                with sqlite3.connect(db_path, timeout=5.0) as conn:
                    _init_sqlite_table(conn)
                    conn.execute("""
                        INSERT OR REPLACE INTO oauth_states (state_hash, payload, expires_at, created_at)
                        VALUES (?, ?, ?, ?)
                    """, (state_hash, json.dumps(state_payload), expires_at, now))
                    conn.commit()
            except Exception as exc:
                logger.warning("Persistent OAuth state save failed, falling back to in-memory: %s", exc)

    # Diagnostic logging: safe metadata only (no raw tokens or secrets)
    logger.info("OAuth state registered: ttl=%ds, redirect_uri=%s", STATE_TTL_SECONDS, redirect_uri)


def verify_and_consume_oauth_state(state: str) -> Optional[Dict[str, Any]]:
    if not state or not isinstance(state, str):
        logger.warning("OAuth state verification rejected: empty or invalid state")
        return None

    now = time.time()
    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()

    with _STATE_LOCK:
        _clean_expired_states()

        # 1. Check persistent storage first (atomic single-use consume)
        db_path = _get_storage_db_path()
        if db_path and db_path.exists():
            try:
                with sqlite3.connect(db_path, timeout=5.0) as conn:
                    _init_sqlite_table(conn)
                    cursor = conn.cursor()
                    cursor.execute("SELECT payload, expires_at FROM oauth_states WHERE state_hash = ?", (state_hash,))
                    row = cursor.fetchone()
                    if row:
                        payload_str, expires_at = row
                        cursor.execute("DELETE FROM oauth_states WHERE state_hash = ?", (state_hash,))
                        conn.commit()

                        _ACTIVE_STATES.pop(state, None)

                        if expires_at < now:
                            logger.warning("OAuth state verification rejected: state has expired (persistent)")
                            return None

                        logger.info("OAuth state successfully verified and consumed from persistent store")
                        return json.loads(payload_str)
            except Exception as exc:
                logger.warning("Persistent OAuth state lookup encountered error, checking in-memory: %s", exc)

        # 2. Check in-memory store
        data = _ACTIVE_STATES.pop(state, None)
        if not data:
            logger.warning("OAuth state verification rejected: state not found or already consumed")
            return None

        if data.get("expires_at", 0) < now:
            logger.warning("OAuth state verification rejected: state has expired (in-memory)")
            return None

        logger.info("OAuth state successfully verified and consumed from in-memory store")
        return data


def clear_oauth_states() -> None:
    """Clear all stored states in memory and persistent storage (testing helper)."""
    with _STATE_LOCK:
        _ACTIVE_STATES.clear()
        db_path = _get_storage_db_path()
        if db_path and db_path.exists():
            try:
                with sqlite3.connect(db_path, timeout=5.0) as conn:
                    _init_sqlite_table(conn)
                    conn.execute("DELETE FROM oauth_states")
                    conn.commit()
            except Exception:
                pass


def is_google_auth_configured() -> bool:
    """Verify if Google OAuth Client credentials are configured."""
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def generate_pkce_pair() -> Tuple[str, str]:
    """Generate PKCE code_verifier and S256 code_challenge (RFC 7636)."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def generate_state() -> str:
    """Generate cryptographically secure state parameter for CSRF protection."""
    return secrets.token_urlsafe(32)


def get_google_auth_redirect_uri() -> str:
    """
    Determine the canonical redirect URI for Google Sign-In.
    Prefers GOOGLE_AUTH_REDIRECT_URI if set, then GOOGLE_REDIRECT_URI,
    or falls back to localhost frontend auth callback.
    """
    if getattr(settings, "GOOGLE_AUTH_REDIRECT_URI", None) and settings.GOOGLE_AUTH_REDIRECT_URI.strip():
        return settings.GOOGLE_AUTH_REDIRECT_URI.strip()
    if getattr(settings, "GOOGLE_REDIRECT_URI", None) and settings.GOOGLE_REDIRECT_URI.strip():
        return settings.GOOGLE_REDIRECT_URI.strip()
    frontend = get_frontend_base_url()
    return f"{frontend}/auth/google/callback"


def get_frontend_base_url() -> str:
    """Determine the approved frontend URL for redirects."""
    if getattr(settings, "FRONTEND_URL", None) and settings.FRONTEND_URL.strip():
        return settings.FRONTEND_URL.strip().rstrip("/")
    return "http://localhost:5173"


def _url_origin(value: str) -> str | None:
    """Return a normalized http(s) origin, or None for an unusable value."""
    try:
        parsed = urllib.parse.urlparse((value or "").strip())
    except ValueError:
        return None
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    if parsed.username is not None or parsed.password is not None or parsed.fragment:
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if not host:
        return None
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    default_port = 443 if parsed.scheme.lower() == "https" else 80
    if port is not None and port != default_port:
        host = f"{host}:{port}"
    return f"{parsed.scheme.lower()}://{host}"


def allowed_redirect_origins() -> set[str]:
    """Origins configured for this deployment; Google still checks exact URIs."""
    configured = (
        get_frontend_base_url(),
        getattr(settings, "GOOGLE_AUTH_REDIRECT_URI", ""),
        getattr(settings, "GOOGLE_REDIRECT_URI", ""),
    )
    origins = set()
    for value in configured:
        origin = _url_origin(value or "")
        if origin:
            origins.add(origin)
    return origins


def validate_oauth_redirect_uri(redirect_uri: str | None = None) -> str:
    """Reject redirect URIs outside the operator-configured origins."""
    candidate = (redirect_uri or "").strip() or get_google_auth_redirect_uri()
    origin = _url_origin(candidate)
    if not origin:
        raise ValueError("Google redirect URI must be an absolute http(s) URL")
    if getattr(settings, "PRODUCTION_MODE", False) and not origin.startswith("https://"):
        raise ValueError("Google redirect URI must use HTTPS in production")
    if origin not in allowed_redirect_origins():
        raise ValueError("Google redirect URI origin is not configured for this deployment")
    return candidate


def build_google_auth_url(
    user_id: Optional[str] = None,
    redirect_uri: Optional[str] = None,
) -> Dict[str, str]:
    """
    Construct Google OAuth authorization URL with PKCE and state CSRF protection.
    Saves state and code_verifier for verification upon callback.
    """
    if not is_google_auth_configured():
        raise ValueError(
            "Google OAuth is not configured. Please set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env"
        )

    state = generate_state()
    verifier, challenge = generate_pkce_pair()
    callback_uri = validate_oauth_redirect_uri(redirect_uri)
    stored_user_id = user_id or "anonymous_auth"

    save_oauth_state(
        state=state,
        code_verifier=verifier,
        redirect_uri=callback_uri,
        user_id=stored_user_id,
    )

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": callback_uri,
        "response_type": "code",
        "scope": " ".join(GOOGLE_SIGNIN_SCOPES),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "access_type": "online",
        "prompt": "select_account",
    }

    authorization_url = f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}"
    return {
        "authorization_url": authorization_url,
        "state": state,
        "code_verifier": verifier,
        "redirect_uri": callback_uri,
    }


def exchange_code_for_google_tokens(
    code: str,
    code_verifier: str,
    redirect_uri: str,
) -> Dict[str, Any]:
    """
    Exchange authorization code for tokens securely on backend using PKCE.
    Google client secret is kept strictly on the backend and never exposed.
    """
    if not is_google_auth_configured():
        raise ValueError("Google OAuth credentials are not configured on server.")

    data = urllib.parse.urlencode({
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    }).encode("utf-8")

    req = urllib.request.Request(
        GOOGLE_TOKEN_URL,
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            tokens = json.loads(resp.read().decode("utf-8"))
            return tokens
    except urllib.error.HTTPError as exc:
        err_msg = exc.read().decode("utf-8", errors="replace")
        logger.error("Google token exchange failed: %d - %s", exc.code, err_msg)
        raise ValueError(f"Google token exchange failed: {exc.code} {err_msg}") from exc
    except Exception as exc:
        logger.error("Google token exchange network error: %s", exc)
        raise ValueError(f"Google token exchange failed: {exc}") from exc


def verify_google_id_token(
    id_token_jwt: str,
    client_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Verify Google OpenID Connect ID token using Google's official verification library.

    Strict security validations:
    1. Cryptographic signature verified against Google's public certs.
    2. Audience matches configured GOOGLE_CLIENT_ID.
    3. Issuer is accounts.google.com or https://accounts.google.com.
    4. Token is not expired.
    5. User email must be verified (email_verified is True).
    6. Extract stable 'sub' identifier.
    """
    expected_client_id = client_id or settings.GOOGLE_CLIENT_ID
    if not expected_client_id:
        raise ValueError("Cannot verify ID token: GOOGLE_CLIENT_ID is not configured.")

    request = google_requests.Request()
    try:
        claims = google_id_token.verify_oauth2_token(
            id_token_jwt,
            request,
            audience=expected_client_id,
        )
    except Exception as exc:
        logger.error("Failed Google ID token verification: %s", exc)
        raise ValueError(f"Google ID token verification failed: {exc}") from exc

    return _validate_claims(claims, expected_client_id)


def _validate_claims(claims: Dict[str, Any], expected_audience: str) -> Dict[str, Any]:
    """Enforce security rules on extracted Google token claims."""
    # 1. Issuer verification
    issuer = claims.get("iss")
    if issuer not in ("accounts.google.com", "https://accounts.google.com"):
        raise ValueError(f"Invalid Google ID token issuer: {issuer}")

    # 2. Audience verification
    aud = claims.get("aud")
    if expected_audience and aud != expected_audience:
        raise ValueError(f"Audience mismatch: expected '{expected_audience}', got '{aud}'")

    # 3. Expiration verification
    exp = claims.get("exp")
    if not isinstance(exp, (int, float)) or isinstance(exp, bool):
        raise ValueError("Google ID token is missing a valid expiration claim.")
    exp_dt = datetime.fromtimestamp(exp, tz=timezone.utc)
    if exp_dt < datetime.now(timezone.utc):
        raise ValueError("Google ID token has expired.")

    # 4. Verified email requirement
    email_verified = claims.get("email_verified")
    if not email_verified:
        raise ValueError("Google account email is not verified. Please verify your email with Google.")

    # 5. Required identity fields
    sub = claims.get("sub")
    email = claims.get("email")
    if not sub:
        raise ValueError("Google ID token is missing the subject ('sub') claim.")
    if not email:
        raise ValueError("Google ID token is missing the 'email' claim.")

    return {
        "sub": str(sub),
        "email": str(email).strip().lower(),
        "name": claims.get("name") or claims.get("given_name") or email.split("@")[0].capitalize(),
        "picture": claims.get("picture") or "",
        "email_verified": bool(email_verified),
    }
