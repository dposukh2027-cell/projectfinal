from sqlalchemy import select

from app.core.security import hash_password
from app.repositories.database import SessionLocal, init_db
from app.repositories.models import User


def main() -> None:
    init_db()
    users = (("client", "client", "client-demo-password"), ("agent", "agent", "agent-demo-password"))
    with SessionLocal() as session:
        for username, role, password in users:
            if not session.scalar(select(User).where(User.username == username)):
                session.add(User(username=username, role=role, password_hash=hash_password(password)))
        session.commit()
    print("Initialization complete. Demo users: client / agent; change demo passwords before deployment.")


if __name__ == "__main__":
    main()
