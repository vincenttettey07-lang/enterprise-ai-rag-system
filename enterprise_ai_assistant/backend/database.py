import os 

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session

load_dotenv()

# Database configuration
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite://./enterprise_assistant.db")

#SQlite requires this setting for FastAPI development.
connect_args = (
    {"check_same_thread": False}
    if DATABASE_URL.startswith("sqlite")
    else {}
)


# Create database engine
engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args
)


#Create database session
SessionLocal = sessionmaker(
    autocommit = False,
    autoflush = False,
    bind = engine
)


#Base class for all database models
class Base(DeclarativeBase):
    pass

#Database dependency
def get_db():
    db: Session = SessionLocal()

    try:
        yield db
    finally:
        db.close()
        