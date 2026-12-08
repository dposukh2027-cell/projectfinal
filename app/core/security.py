from datetime import datetime, timedelta, timezone
import hashlib

import bcrypt
from jose import JWTError, jwt

from app.core.config import get_settings


def hash_password(password: str) -> str:
    derived = hashlib.sha256(password.encode()).hexdigest().encode()
    return bcrypt.hashpw(derived, bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        derived = hashlib.sha256(password.encode()).hexdigest().encode()
        return bcrypt.checkpw(derived, hashed.encode())
    except ValueError:
        return False


def create_access_token(subject: str, role: str) -> str:
    settings = get_settings()
    expiry = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({"sub": subject, "role": role, "exp": expiry}, settings.jwt_secret.get_secret_value(), algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, str] | None:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret.get_secret_value(), algorithms=[settings.jwt_algorithm])
        if not payload.get("sub") or payload.get("role") not in {"client", "agent"}:
            return None
        return {"sub": str(payload["sub"]), "role": str(payload["role"])}
    except JWTError:
        return None
