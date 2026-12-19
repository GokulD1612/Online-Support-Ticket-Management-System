import os

from .database import Base, SessionLocal, engine
from .models import User
from .auth import hash_password


def main() -> None:
    email = os.getenv("ADMIN_EMAIL")
    password = os.getenv("ADMIN_PASSWORD")
    if not email or not password:
        raise SystemExit("Set ADMIN_EMAIL and ADMIN_PASSWORD before running this script.")
    if len(password) < 8:
        raise SystemExit("ADMIN_PASSWORD must contain at least 8 characters.")

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == email.lower()).first()
        if existing:
            raise SystemExit("An account with ADMIN_EMAIL already exists.")
        db.add(User(name="Administrator", email=email.lower(), password=hash_password(password), role="admin"))
        db.commit()
        print("Administrator account created.")
    finally:
        db.close()


if __name__ == "__main__":
    main()