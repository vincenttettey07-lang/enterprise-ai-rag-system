from getpass import getpass 
from sqlalchemy.orm import Session

from .database import SessionLocal
from  .models import User
from .auth.security import hash_password
from sqlalchemy.exc import SQLAlchemyError

def create_admin():

    db: Session = SessionLocal()

    try:

        # Check if administrator already exist
        existing_admin = db.query(User).filter(
            User.role == "admin"
        ).first()

        if existing_admin:
            print("An administrator already exists.")
            return

        print("Create your administrator account")

        full_name = input("Full name: ").strip()
        email = input("Email: ").strip().lower()
        print("Password input is hidden; type it and press Enter.")
        password = getpass("Password: ")
        confirm_password = getpass("Confirm password: ")


        if not full_name or not email:
            print("Name and email are required.")
            return

        if password != confirm_password:
            print("Password do not match.")
            return

        if len(password) < 12:
            print("Password must contain at least 12 characters.")
            return

        existing_user = db.query(User).filter(
            User.email == email
        ).first()

        if existing_user:
            print("This email already belongs to another user.")
            return
        admin = User(
            full_name=full_name,
            email=email,
            hashed_password=hash_password(password),
            role="admin",
            is_active=True
        )

        db.add(admin)
        db.commit()

        print("Administrator created succesfully!")

    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError(
            "Could not create administrator because the database schema is "
            "out of date. Run `python -m alembic upgrade head` and try again."
        ) from exc

    finally:
        db.close()



if __name__ == "__main__":
    create_admin()
