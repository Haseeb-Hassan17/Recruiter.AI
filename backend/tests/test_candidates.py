"""Candidates + resumes API tests: real routes/services, in-memory SQLite, fake storage."""

import io
import uuid

import pytest
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.security import CurrentUser, get_current_user
from app.db.session import Base, get_db
from app.main import app
from app.models import Candidate, Resume  # noqa: F401  (registers the tables)
from app.services.storage import StorageError, StorageNotConfigured, get_storage
from app.services.text_extraction import DOCX_MIME, PDF_MIME, ExtractionError, extract_text

USER_ID = str(uuid.uuid4())


class FakeStorage:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.fail_upload = False
        self.unconfigured = False

    async def upload(self, path, data, content_type):
        if self.unconfigured:
            raise StorageNotConfigured("no key")
        if self.fail_upload:
            raise StorageError("boom")
        self.objects[path] = data

    async def delete(self, path):
        self.objects.pop(path, None)

    async def signed_url(self, path, expires_in, download_as=None):
        if self.unconfigured:
            raise StorageNotConfigured("no key")
        return f"https://storage.test/sign/{path}?token=abc&exp={expires_in}"


def make_pdf(text: str) -> bytes:
    """Smallest valid one-page PDF that pypdf can extract text from."""
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 100] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        None,
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    stream = f"BT /F1 12 Tf 10 50 Td ({text}) Tj ET".encode()
    objs[3] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref)
    return out


def make_docx(text: str) -> bytes:
    doc = Document()
    doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.fixture
def storage():
    return FakeStorage()


@pytest.fixture
def cand_client(storage):
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Session = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)

    async def override_db():
        async with Session() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_storage] = lambda: storage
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
    r = client.post("/candidates", json={"full_name": "Ada Lovelace", **over})
    assert r.status_code == 201, r.text
    return r.json()


def upload(client, cid, name="cv.pdf", data=None, mime="application/pdf"):
    data = make_pdf("Python developer") if data is None else data
    return client.post(f"/candidates/{cid}/resumes", files={"file": (name, data, mime)})


# ------------------------------------------------------------- candidates


def test_requires_auth(client):
    assert client.get("/candidates").status_code == 401
    assert client.post("/candidates", json={"full_name": "x"}).status_code == 401


def test_create_normalises_email_and_blanks(cand_client):
    c = make(cand_client, email="  Ada@Example.COM ", phone="  ", location=" Lahore ")
    assert c["email"] == "ada@example.com"
    assert c["phone"] is None
    assert c["location"] == "Lahore"
    assert make(cand_client, full_name="No Email", email="")["email"] is None


@pytest.mark.parametrize(
    "body",
    [{"full_name": "   "}, {}, {"full_name": "x", "email": "not-an-email"}],
)
def test_create_validation(cand_client, body):
    assert cand_client.post("/candidates", json=body).status_code == 422


def test_duplicate_email_is_case_insensitive(cand_client):
    make(cand_client, email="dup@example.com")
    r = cand_client.post("/candidates", json={"full_name": "Other", "email": "DUP@example.com"})
    assert r.status_code == 409
    # several candidates without email are fine
    make(cand_client, full_name="A")
    make(cand_client, full_name="B")


def test_get_404_and_detail(cand_client):
    assert cand_client.get(f"/candidates/{uuid.uuid4()}").status_code == 404
    c = make(cand_client)
    body = cand_client.get(f"/candidates/{c['id']}").json()
    assert body["id"] == c["id"] and body["resumes"] == []


def test_list_search_paginate(cand_client):
    make(cand_client, full_name="Grace Hopper", email="grace@navy.mil")
    make(cand_client, full_name="Alan Turing")
    make(cand_client, full_name="100% Real")
    assert cand_client.get("/candidates").json()["total"] == 3
    assert cand_client.get("/candidates?q=grace").json()["total"] == 1
    assert cand_client.get("/candidates?q=navy.mil").json()["total"] == 1
    assert cand_client.get("/candidates?q=%25").json()["total"] == 1  # '%' is literal
    page = cand_client.get("/candidates?limit=2&offset=2").json()
    assert page["total"] == 3 and len(page["items"]) == 1


def test_update_partial_and_duplicate(cand_client):
    a = make(cand_client, email="a@example.com", location="Lahore")
    b = make(cand_client, full_name="B", email="b@example.com")
    r = cand_client.patch(f"/candidates/{a['id']}", json={"full_name": " New "})
    assert r.json()["full_name"] == "New" and r.json()["location"] == "Lahore"
    # keeping own email is fine
    assert cand_client.patch(f"/candidates/{a['id']}", json={"email": "A@example.com"}).status_code == 200
    # taking someone else's is not
    assert cand_client.patch(f"/candidates/{b['id']}", json={"email": "a@example.com"}).status_code == 409
    # clearing optional field
    assert cand_client.patch(f"/candidates/{a['id']}", json={"location": None}).json()["location"] is None
    assert cand_client.patch(f"/candidates/{uuid.uuid4()}", json={"location": "x"}).status_code == 404


def test_delete_removes_files(cand_client, storage):
    c = make(cand_client)
    assert upload(cand_client, c["id"]).status_code == 201
    assert len(storage.objects) == 1
    assert cand_client.delete(f"/candidates/{c['id']}").status_code == 204
    assert storage.objects == {}
    assert cand_client.get(f"/candidates/{c['id']}").status_code == 404
    assert cand_client.delete(f"/candidates/{c['id']}").status_code == 404


# ---------------------------------------------------------------- resumes


def test_upload_pdf_stores_file_metadata_and_text(cand_client, storage):
    c = make(cand_client)
    pdf = make_pdf("Python developer")
    r = upload(cand_client, c["id"], data=pdf)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["mime_type"] == PDF_MIME
    assert body["version"] == 1
    assert body["file_size_bytes"] == len(pdf)
    assert len(body["checksum"]) == 64
    assert body["processing_status"] == "completed" and body["has_text"] is True
    (path,) = storage.objects
    assert path.startswith(f"candidates/{c['id']}/") and path.endswith(".pdf")

    detail = cand_client.get(f"/candidates/{c['id']}/resumes/{body['id']}").json()
    assert "Python developer" in detail["extracted_text"]
    assert len(cand_client.get(f"/candidates/{c['id']}").json()["resumes"]) == 1


def test_upload_docx_and_versioning(cand_client):
    c = make(cand_client)
    assert upload(cand_client, c["id"]).json()["version"] == 1
    r = upload(cand_client, c["id"], name="cv.docx", data=make_docx("Senior engineer"), mime=DOCX_MIME)
    assert r.status_code == 201
    assert r.json()["version"] == 2 and r.json()["mime_type"] == DOCX_MIME
    detail = cand_client.get(f"/candidates/{c['id']}/resumes/{r.json()['id']}").json()
    assert "Senior engineer" in detail["extracted_text"]


def test_upload_rejections(cand_client, storage):
    c = make(cand_client)
    cid = c["id"]
    assert upload(cand_client, cid, name="cv.txt", data=b"hello").status_code == 422
    assert upload(cand_client, cid, name="cv.pdf", data=b"not a pdf").status_code == 422  # spoofed
    assert upload(cand_client, cid, name="cv.docx", data=b"PK-not-zip").status_code == 422
    assert upload(cand_client, cid, name="cv.docx", data=make_pdf("x")).status_code == 422
    assert upload(cand_client, cid, name="cv.pdf", data=b"").status_code == 422
    big = b"%PDF-" + b"0" * (10 * 1024 * 1024)
    assert upload(cand_client, cid, name="cv.pdf", data=big).status_code == 413
    assert upload(cand_client, str(uuid.uuid4())).status_code == 404
    assert storage.objects == {}  # nothing stored for any rejected upload


def test_duplicate_file_rejected(cand_client, storage):
    c = make(cand_client)
    data = make_pdf("same")
    assert upload(cand_client, c["id"], data=data).status_code == 201
    assert upload(cand_client, c["id"], name="copy.pdf", data=data).status_code == 409
    assert len(storage.objects) == 1


def test_unsafe_filename_is_sanitised(cand_client, storage):
    c = make(cand_client)
    r = upload(cand_client, c["id"], name="../../etc/<evil>.pdf")
    assert r.status_code == 201
    assert "/" not in r.json()["original_filename"] and "<" not in r.json()["original_filename"]
    assert all(".." not in p for p in storage.objects)


def test_corrupt_pdf_is_saved_but_marked_failed(cand_client):
    c = make(cand_client)
    r = upload(cand_client, c["id"], data=b"%PDF-1.4 garbage")
    assert r.status_code == 201
    assert r.json()["processing_status"] == "failed" and r.json()["has_text"] is False


def test_storage_failure_saves_nothing(cand_client, storage):
    c = make(cand_client)
    storage.fail_upload = True
    assert upload(cand_client, c["id"]).status_code == 502
    storage.unconfigured = True
    assert upload(cand_client, c["id"]).status_code == 503
    assert cand_client.get(f"/candidates/{c['id']}").json()["resumes"] == []


def test_download_returns_signed_url(cand_client):
    c = make(cand_client)
    rid = upload(cand_client, c["id"]).json()["id"]
    r = cand_client.get(f"/candidates/{c['id']}/resumes/{rid}/download")
    assert r.status_code == 200
    assert r.json()["url"].startswith("https://storage.test/sign/candidates/")
    assert r.json()["expires_in"] > 0
    other = make(cand_client, full_name="Other")
    # a resume can't be fetched through a different candidate's URL
    assert cand_client.get(f"/candidates/{other['id']}/resumes/{rid}/download").status_code == 404
    assert cand_client.get(f"/candidates/{c['id']}/resumes/{uuid.uuid4()}/download").status_code == 404


# --------------------------------------------------------- text extraction


def test_extract_text_unit():
    assert "Hello" in extract_text(make_pdf("Hello"), PDF_MIME)
    assert "Hi there" in extract_text(make_docx("Hi there"), DOCX_MIME)
    with pytest.raises(ExtractionError):
        extract_text(b"junk", PDF_MIME)
    with pytest.raises(ExtractionError):
        extract_text(b"junk", DOCX_MIME)


# ------------------------------------------------- real storage client (HTTP)


def test_supabase_storage_http_calls():
    """Exercises the real SupabaseStorage code path against a mocked HTTP transport."""
    import asyncio

    import httpx

    from app.services.storage import SupabaseStorage

    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if "/object/sign/" in request.url.path:
            return httpx.Response(200, json={"signedURL": "/object/sign/resumes/a.pdf?token=t"})
        return httpx.Response(200, json={})

    s = SupabaseStorage("https://x.supabase.co", "svc-key", "resumes")
    s._transport = httpx.MockTransport(handler)

    async def run():
        await s.upload("candidates/1/a.pdf", b"data", "application/pdf")
        url = await s.signed_url("candidates/1/a.pdf", 300, download_as="my cv.pdf")
        await s.delete("candidates/1/a.pdf")
        return url

    url = asyncio.run(run())
    up = seen[0]
    assert up.method == "POST" and up.url.path == "/storage/v1/object/resumes/candidates/1/a.pdf"
    assert up.headers["authorization"] == "Bearer svc-key"
    assert up.headers["content-type"] == "application/pdf"
    assert up.headers["x-upsert"] == "false"
    assert url.startswith("https://x.supabase.co/storage/v1/object/sign/resumes/a.pdf?token=t")
    assert url.endswith("&download=my%20cv.pdf")
    assert seen[2].method == "DELETE"
