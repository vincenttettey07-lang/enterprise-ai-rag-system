import os

from sqlalchemy.orm import Session

from .auth.security import hash_password
from .database import engine
from .models import User


def seed_admin():
    email = os.getenv("DEMO_EMAIL", "").strip().lower()
    password = os.getenv("DEMO_PASSWORD", "")

    if not email or not password:
        print("Demo variables not set, skipping.")
        return

    with Session(engine) as db:
        if db.query(User).filter(User.email == email).first():
            print("Demo admin already exists.")
            return

        db.add(User(
            full_name="Demo Admin",
            email=email,
            hashed_password=hash_password(password),
            role="admin",
        ))
        db.commit()
        print("Demo admin created.")


if __name__ == "__main__":
    seed_admin()
