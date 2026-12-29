from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import sessionmaker

import crud
from database import Base, create_sqlite_engine, get_db, get_readonly_db
from main import app, get_now
from orm_models import User
from pydantic_schemas import Event
from tests import seed

MOCK_DB = Path(__file__).parent / "tests" / "mock.db"

@pytest.fixture(scope="session")
def db():
    engine = create_sqlite_engine(str(MOCK_DB))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    # teardown
    session.close()
    engine.dispose()

@pytest.fixture(scope="session")
def readonly_db(db):
    engine = create_sqlite_engine(str(MOCK_DB), readonly=True)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    # teardown
    session.close()
    engine.dispose()

@pytest.fixture(scope="session")
def client(db, readonly_db):
    def override_get_db():
        yield db

    def override_get_readonly_db():
        yield readonly_db

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_readonly_db] = override_get_readonly_db
    app.dependency_overrides[get_now] = lambda: seed.FIXED_NOW
    yield TestClient(app)
    app.dependency_overrides.clear()

@pytest.fixture(scope="session", autouse=True)
def seed_database(db):
    seed.seed(db, seed.FIXED_NOW)

@pytest.fixture
def user_id(db):
    user_id = f"test-user-{uuid4()}"
    yield user_id
    # teardown
    db.rollback()
    db.execute(delete(User).where(User.user_id == user_id))
    db.commit()

@pytest.fixture
def make_event(user_id) -> Callable[..., dict]:
    session_id = str(uuid4()).upper()

    def _make(name: str, moment: datetime, **overrides) -> dict:
        return {
            "event_id": str(uuid4()).upper(),
            "event_name": name,
            "user_id": user_id,
            "session_id": session_id,
            "app_id": seed.MAIN_APP,
            "timestamp": moment.isoformat(),
            "properties": {},
            **overrides
        }
    return _make

@pytest.fixture
def store(db) -> Callable[..., None]:
    def _store(*events: dict):
        context = {"received_at": seed.FIXED_NOW}
        crud.create_events(db, [Event.model_validate(event, context=context) for event in events], seed.FIXED_NOW)
    return _store
