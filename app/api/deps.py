from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.repositories.database import get_session
from app.repositories.models import User
from app.schemas.errors import AppError

bearer = HTTPBearer(auto_error=False)


def get_db(session: Session = Depends(get_session)) -> Session:
    return session


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), session: Session = Depends(get_db)) -> User:
    if not credentials:
        raise AppError(401, "unauthorized", "Authentication required")
    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise AppError(401, "unauthorized", "Invalid or expired token")
    from sqlalchemy import select
    user = session.scalar(select(User).where(User.id == int(payload["sub"])))
    if not user or user.role != payload["role"]:
        raise AppError(401, "unauthorized", "Invalid or expired token")
    return user


def require_role(role: str):
    def dependency(user: User = Depends(current_user)) -> User:
        if user.role != role:
            raise AppError(403, "forbidden", "Insufficient permissions")
        return user
    return dependency
