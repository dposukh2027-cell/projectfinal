from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.security import create_access_token
from app.schemas.models import LoginRequest, RegistrationRequest, TokenResponse
from app.services.auth import authenticate, register_client

router = APIRouter(tags=["auth"])


@router.post("/auth/token", response_model=TokenResponse)
def login(data: LoginRequest, session: Session = Depends(get_db)):
    user = authenticate(session, data.username, data.password)
    return TokenResponse(access_token=create_access_token(str(user.id), user.role), role=user.role)


@router.post("/auth/register", response_model=TokenResponse, status_code=201)
def register(data: RegistrationRequest, session: Session = Depends(get_db)):
    user = register_client(session, data)
    return TokenResponse(access_token=create_access_token(str(user.id), user.role), role=user.role)
