
import pytest

from sqlalchemy.orm import sessionmaker

from app.db.database import Base, create_db_engine

# Import models to register all tables.
from app.db import models


@pytest.fixture
def db_session(tmp_path):

    database_file = tmp_path / "test_ndr.db"

    engine = create_db_engine(
        f"sqlite:///{database_file}"
    )

    Base.metadata.create_all(bind=engine)

    TestSession = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False
    )

    session = TestSession()

    try:
        yield session

    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
