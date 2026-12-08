from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.repositories.models import User
from app.schemas.errors import AppError
from app.schemas.models import RegistrationRequest


def authenticate(session: Session, username: str, password: str) -> User:
    user = session.scalar(select(User).where(User.username == username))
    if not user or not verify_password(password, user.password_hash):
        raise AppError(401, "unauthorized", "Invalid username or password")
    return user


def register_client(session: Session, data: RegistrationRequest) -> User:
    username = data.username.lower()
    if session.scalar(select(User.id).where(User.username == username)):
        raise AppError(409, "username_taken", "This username is already registered")
    user = User(username=username, role="client", password_hash=hash_password(data.password))
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise AppError(409, "username_taken", "This username is already registered") from exc
    session.refresh(user)
    return user
