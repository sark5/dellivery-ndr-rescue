
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    """Base class for all database models."""
    pass


def create_db_engine(database_url: str):

    connect_args = {}

    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    engine = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True
    )

    if database_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(
            dbapi_connection,
            connection_record
        ):

            cursor = dbapi_connection.cursor()

            cursor.execute("PRAGMA foreign_keys=ON")

            cursor.close()

    return engine


engine = create_db_engine(settings.database_url)


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False
)


def get_db():

    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()
