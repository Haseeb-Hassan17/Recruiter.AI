"""Jobs API tests: real routes + service against an in-memory SQLite DB."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.security import CurrentUser, get_current_user
from app.db.session import Base, get_db
from app.main import app
from app.models import Job  # noqa: F401  (registers the table)

USER_ID = str(uuid.uuid4())


@pytest.fixture
def jobs_client():
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Session = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)

    async def override_db():
        async with Session() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=USER_ID, email="hr@example.com", role="authenticated"
    )
    with TestClient(app) as c:
        c.portal.call(_create_tables, engine)
        yield c
    app.dependency_overrides.clear()


async def _create_tables(engine):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def make(client, **over):
    body = {"title": "Backend Engineer", **over}
    r = client.post("/jobs", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_requires_auth(client):
    assert client.get("/jobs").status_code == 401
    assert client.post("/jobs", json={"title": "x"}).status_code == 401


def test_create_defaults_to_draft(jobs_client):
    job = make(jobs_client, department="Eng", experience_min=2, experience_max=5)
    assert job["status"] == "draft"
    assert job["created_by"] == USER_ID
    assert job["title"] == "Backend Engineer"


@pytest.mark.parametrize(
    "body",
    [
        {"title": "   "},
        {},
        {"title": "x", "employment_type": "freelance"},
        {"title": "x", "experience_min": 5, "experience_max": 2},
        {"title": "x", "experience_min": -1},
    ],
)
def test_create_validation(jobs_client, body):
    assert jobs_client.post("/jobs", json=body).status_code == 422


def test_get_and_404(jobs_client):
    job = make(jobs_client)
    assert jobs_client.get(f"/jobs/{job['id']}").json()["id"] == job["id"]
    assert jobs_client.get(f"/jobs/{uuid.uuid4()}").status_code == 404
    assert jobs_client.get("/jobs/not-a-uuid").status_code == 422


def test_list_filter_search_paginate(jobs_client):
    make(jobs_client, title="Python Dev")
    b = make(jobs_client, title="Designer")
    make(jobs_client, title="100% Remote")
    jobs_client.post(f"/jobs/{b['id']}/status", json={"status": "published"})

    assert jobs_client.get("/jobs").json()["total"] == 3
    assert jobs_client.get("/jobs?status=published").json()["total"] == 1
    assert jobs_client.get("/jobs?q=python").json()["total"] == 1
    assert jobs_client.get("/jobs?q=%25").json()["total"] == 1  # '%' is literal
    page = jobs_client.get("/jobs?limit=2&offset=2").json()
    assert page["total"] == 3 and len(page["items"]) == 1


def test_partial_update(jobs_client):
    job = make(jobs_client, location="Lahore")
    r = jobs_client.patch(f"/jobs/{job['id']}", json={"title": " New title "})
    assert r.status_code == 200
    assert r.json()["title"] == "New title"
    assert r.json()["location"] == "Lahore"  # untouched
    r = jobs_client.patch(f"/jobs/{job['id']}", json={"location": None})
    assert r.json()["location"] is None


def test_update_cannot_break_experience_range(jobs_client):
    job = make(jobs_client, experience_min=2, experience_max=5)
    r = jobs_client.patch(f"/jobs/{job['id']}", json={"experience_min": 9})
    assert r.status_code == 422
    assert jobs_client.get(f"/jobs/{job['id']}").json()["experience_min"] == 2


def test_status_transitions(jobs_client):
    job = make(jobs_client)
    url = f"/jobs/{job['id']}/status"
    assert jobs_client.post(url, json={"status": "closed"}).status_code == 409  # draft->closed
    assert jobs_client.post(url, json={"status": "published"}).json()["status"] == "published"
    assert jobs_client.post(url, json={"status": "paused"}).json()["status"] == "paused"
    assert jobs_client.post(url, json={"status": "bogus"}).status_code == 422


def test_archive_is_soft_idempotent_and_readonly(jobs_client):
    job = make(jobs_client)
    assert jobs_client.delete(f"/jobs/{job['id']}").status_code == 204
    assert jobs_client.delete(f"/jobs/{job['id']}").status_code == 204
    assert jobs_client.get(f"/jobs/{job['id']}").json()["status"] == "archived"
    assert jobs_client.get("/jobs").json()["total"] == 0
    assert jobs_client.get("/jobs?status=archived").json()["total"] == 1
    assert jobs_client.patch(f"/jobs/{job['id']}", json={"title": "x"}).status_code == 409
    url = f"/jobs/{job['id']}/status"
    assert jobs_client.post(url, json={"status": "published"}).status_code == 409
