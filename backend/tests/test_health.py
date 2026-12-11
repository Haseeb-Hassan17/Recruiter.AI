from unittest.mock import AsyncMock

from sqlalchemy.exc import OperationalError

from app.db.session import get_db
from app.main import app


def test_liveness(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_ok(client):
    fake_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: fake_db

    response = client.get("/health/db")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    fake_db.execute.assert_called_once()


def test_readiness_db_down(client):
    fake_db = AsyncMock()
    fake_db.execute.side_effect = OperationalError("select 1", {}, Exception("down"))
    app.dependency_overrides[get_db] = lambda: fake_db

    response = client.get("/health/db")

    assert response.status_code == 503
    assert response.json()["database"] == "unreachable"

