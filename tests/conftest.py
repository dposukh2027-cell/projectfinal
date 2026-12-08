import os

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test-support.db"
os.environ["AI_PROVIDER"] = "mock"
os.environ["AI_ENABLED"] = "true"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.main import app
from app.repositories.database import Base, get_session
from app.repositories.models import User


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    def override_session():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_session] = override_session
    with TestingSession() as session:
        session.add_all([
            User(username="client-one", role="client", password_hash=hash_password("client-password")),
            User(username="client-two", role="client", password_hash=hash_password("second-password")),
            User(username="agent-one", role="agent", password_hash=hash_password("agent-password")),
        ])
        session.commit()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def token(client, username, password):
    response = client.post("/api/auth/token", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]
