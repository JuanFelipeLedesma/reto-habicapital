import os
import sys

# Use a per-process in-memory DB before importing app modules.
os.environ.setdefault("DATABASE_URL", "sqlite:///./_test.db")

ROOT = os.path.dirname(os.path.dirname(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_session
from app.main import create_app


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=eng)
    return eng


@pytest.fixture
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@pytest.fixture
def session(session_factory):
    s = session_factory()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def app_client(engine, session_factory):
    app = create_app()

    def _override_get_session():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_session] = _override_get_session
    with TestClient(app) as client:
        yield client


@pytest.fixture
def make_user(app_client):
    counter = {"n": 0}

    def _make(name: str, email: str | None = None) -> dict:
        counter["n"] += 1
        email = email or f"{name.lower().replace(' ', '.')}.{counter['n']}@example.com"
        r = app_client.post("/users", json={"name": name, "email": email})
        assert r.status_code == 201, r.text
        return r.json()

    return _make


@pytest.fixture
def make_account(app_client):
    def _make(user_id: int, alias: str = "Cuenta principal") -> dict:
        r = app_client.post("/accounts", json={"user_id": user_id, "alias": alias})
        assert r.status_code == 201, r.text
        return r.json()

    return _make
