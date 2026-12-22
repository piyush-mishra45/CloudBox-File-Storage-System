import os, tempfile
from pathlib import Path
import pytest

root = Path(tempfile.mkdtemp(prefix="cloudbox tests "))
os.environ.update(
    SESSION_SECRET="x" * 48,
    APP_ENV="test",
    DATABASE_URL=os.getenv("TEST_DATABASE_URL", "sqlite:///" + str(root / "test.db")),
    LOCAL_STORAGE_ROOT=str(root / "objects"),
    STORAGE_BACKEND=os.getenv("TEST_STORAGE", "local"),
    REDIS_URL="",
    FRONTEND_ORIGIN="http://localhost:5173",
    REQUIRE_SCAN="false",
)
from app.db import engine
from app.schema_v1 import meta
from app.main import app
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.chdir(root)
    meta.create_all(engine)
    yield
    meta.drop_all(engine)


def client():
    return TestClient(app, headers={"origin": "http://localhost:5173"})


def signup(name="alex"):
    c = client()
    r = c.post(
        "/api/v1/auth/register",
        json={
            "name": name,
            "email": name + "@example.org",
            "password": "test passphrase",
        },
    )
    assert r.status_code == 200, r.text
    c.headers.update({"x-csrf-token": r.json()["csrf"]})
    return c


@pytest.fixture
def a():
    return signup()


@pytest.fixture
def b():
    return signup("bea")
