from __future__ import annotations

import itertools
import os
import tempfile

import pytest

# Включаем тестовую БД ДО импорта приложения, чтобы engine создался с этим URL.
_DB_FD, _DB_PATH = tempfile.mkstemp(suffix=".db", prefix="family_cell_test_")
os.close(_DB_FD)
os.environ["FAMILY_CELL_DATABASE_URL"] = f"sqlite:///{_DB_PATH}"
os.environ["FAMILY_CELL_JWT_SECRET"] = "test-secret"
os.environ["FAMILY_CELL_SOS_CANCEL_WINDOW_SECONDS"] = "120"

from fastapi.testclient import TestClient  # noqa: E402

import app.models  # noqa: F401,E402  (регистрация моделей в metadata)
from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)
    try:
        os.remove(_DB_PATH)
    except OSError:
        pass


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


# Глобальный счётчик: схема БД одна на сессию, поэтому email должны быть
# уникальны между тестами, а не только внутри одного теста.
_user_seq = itertools.count(1)


@pytest.fixture()
def make_user(client: TestClient):
    def _make(display_name: str = "User"):
        email = f"user{next(_user_seq)}_{os.getpid()}@example.com"
        password = "password123"
        r = client.post(
            "/auth/register",
            json={"email": email, "password": password, "display_name": display_name},
        )
        assert r.status_code == 201, r.text
        user = r.json()
        r2 = client.post("/auth/login", json={"email": email, "password": password})
        assert r2.status_code == 200, r2.text
        token = r2.json()["access_token"]
        return {"id": user["id"], "email": email, "token": token}

    return _make
