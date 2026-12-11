# Shared fixtures for every test. Two important things:
#   1. DATABASE ISOLATION: every test gets its own empty in-memory SQLite database.
#   2. TIME CONTROL: the `clock` fixture freezes "now" so expiry can be tested exactly.

import os

# The secret key is read when the app is imported, so set a throwaway one first.
# Tests never depend on the real .env file secret key.
os.environ["SECRET_KEY"] = "test-secret-key-only-for-pytest-0123456789abcdef"

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  
from app.database import Base, get_db
from app.main import app
from app.seed import seed_topics
from helpers import make_engine  # one shared engine builder, also used by the persistence test


def pytest_collection_modifyitems(items):
    """Tag each test as `unit` or `api` from the folder it lives in."""
    for item in items:
        path = str(item.fspath)
        if f"{os.sep}unit{os.sep}" in path:
            item.add_marker(pytest.mark.unit)
        elif f"{os.sep}api{os.sep}" in path:
            item.add_marker(pytest.mark.api)


@pytest.fixture
def db_session():
    # Throwaway in-memory database: the piazza.db is never touched.
    # StaticPool makes every connection share that one in-memory database.
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    seed_topics(session)
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(db_session):
    # Make every route use the test session instead of the real database.
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app) 
    app.dependency_overrides.clear()


class Clock:
    """A fake clock. `now` is naive UTC, the same form as app.utils.utcnow()."""

    def __init__(self, start: datetime):
        self.now = start

    def advance(self, **kwargs) -> datetime:
        """Move time forward, for example clock.advance(hours=2)."""
        self.now += timedelta(**kwargs)
        return self.now

    def set(self, value: datetime) -> None:
        self.now = value


@pytest.fixture
def clock(monkeypatch):
    """Freeze the app's notion of 'now'. utcnow is imported by name into several
    modules, so each of them is patched. Every expiry test uses this instead of
    sleeping or editing rows by hand."""
    fake = Clock(datetime(2027, 1, 15, 9, 0, 0))
    for target in (
        "app.utils.utcnow",
        "app.services.utcnow",
        "app.routers.posts.utcnow",
        "app.routers.interactions.utcnow",
        "app.routers.topics.utcnow",
    ):
        monkeypatch.setattr(target, lambda: fake.now)
    return fake
