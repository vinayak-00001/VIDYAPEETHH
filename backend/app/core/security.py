from datetime import UTC, datetime, timedelta
import uuid

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import get_settings

password_hasher = PasswordHash((BcryptHasher(),))


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored hash."""
    return password_hasher.verify(plain_password, password_hash)


def create_access_token(
    subject: str,
    token_version: int = 1,
    expires_minutes: int | None = None,
) -> str:
    """Create a signed, versioned JWT access token for an authenticated admin."""
    settings = get_settings()
    expire_delta = timedelta(minutes=expires_minutes or settings.jwt_expire_minutes)
    now = datetime.now(UTC)
    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + expire_delta,
        "role": "admin",
        "tv": int(token_version),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict | None:
    """Decode and validate an admin JWT token, returning None if invalid, expired, or missing tv."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.PyJWTError:
        return None
    tv = payload.get("tv")
    if (
        payload.get("role") != "admin"
        or not payload.get("sub")
        or isinstance(tv, bool)
        or not isinstance(tv, int)
    ):
        return None
    return payload
