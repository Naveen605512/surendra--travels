"""Authentication, password hashing, session token, and OTP helpers."""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Optional

# Secret key persisted alongside app or from env so sessions survive restarts in dev.
_SECRET_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".session_secret")


def _is_production() -> bool:
    return bool(os.environ.get("VERCEL") or os.environ.get("DATABASE_URL"))


_CACHED_SECRET: Optional[bytes] = None


def _get_secret_key() -> bytes:
    global _CACHED_SECRET
    env_secret = os.environ.get("APP_SECRET_KEY", "").strip()
    if env_secret:
        _CACHED_SECRET = env_secret.encode("utf-8")
        return _CACHED_SECRET
    if _is_production():
        raise RuntimeError("APP_SECRET_KEY environment variable must be set in production.")
    if _CACHED_SECRET is not None:
        return _CACHED_SECRET
    if os.path.exists(_SECRET_FILE):
        try:
            with open(_SECRET_FILE, "r", encoding="utf-8") as f:
                val = f.read().strip()
                if val:
                    _CACHED_SECRET = val.encode("utf-8")
                    return _CACHED_SECRET
        except OSError:
            pass
    generated = secrets.token_hex(32)
    try:
        with open(_SECRET_FILE, "w", encoding="utf-8") as f:
            f.write(generated)
    except OSError:
        pass
    _CACHED_SECRET = generated.encode("utf-8")
    return _CACHED_SECRET


PBKDF2_ITERATIONS = 260_000
SESSION_TTL_SECONDS = 7 * 24 * 3600


def hash_password(password: str) -> str:
    """Hash a password with per-user random salt using PBKDF2-HMAC-SHA256."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash in constant time."""
    try:
        algo, iter_str, salt_b64, digest_b64 = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_session_token(user_id: int, role: str) -> str:
    """Create an HMAC-SHA256 signed session token containing user_id, role, and expiry."""
    payload = {
        "uid": user_id,
        "role": role,
        "exp": int(time.time()) + SESSION_TTL_SECONDS,
        "jti": secrets.token_hex(8),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("ascii").rstrip("=")
    sig = hmac.new(_get_secret_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{payload_b64}.{sig_b64}"


def verify_session_token(token: Optional[str]) -> Optional[dict]:
    """Validate signature and expiration of a session token."""
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(_get_secret_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return None
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def generate_otp() -> str:
    """Generate a cryptographically random 6-digit OTP code."""
    return f"{secrets.randbelow(900000) + 100000}"


def generate_reset_token() -> str:
    """Generate a URL-safe single-use password reset token."""
    return secrets.token_urlsafe(24)
