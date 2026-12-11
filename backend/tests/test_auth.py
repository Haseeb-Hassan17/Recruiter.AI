import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.core import security
from app.core.config import get_settings

AUDIENCE = "authenticated"


@pytest.fixture(scope="module")
def private_key():
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(autouse=True)
def fake_jwks(monkeypatch, private_key):
    """Make the app trust our locally generated key instead of Supabase's."""
    fake = SimpleNamespace(
        get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=private_key.public_key())
    )
    monkeypatch.setattr(security, "get_jwks_client", lambda: fake)


def make_token(key, **overrides):
    issuer = f"{get_settings().supabase_url.rstrip('/')}/auth/v1"
    claims = {
        "sub": "user-123",
        "email": "hr@example.com",
        "role": "authenticated",
        "aud": AUDIENCE,
        "iss": issuer,
        "exp": int(time.time()) + 300,
    }
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm="ES256")


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_me_returns_user(client, private_key):
    r = client.get("/me", headers=auth(make_token(private_key)))
    assert r.status_code == 200
    assert r.json() == {"id": "user-123", "email": "hr@example.com", "role": "authenticated"}


def test_me_requires_token(client):
    r = client.get("/me")
    assert r.status_code == 401


def test_me_rejects_expired(client, private_key):
    token = make_token(private_key, exp=int(time.time()) - 10)
    assert client.get("/me", headers=auth(token)).status_code == 401


def test_me_rejects_wrong_audience(client, private_key):
    token = make_token(private_key, aud="other")
    assert client.get("/me", headers=auth(token)).status_code == 401


def test_me_rejects_wrong_issuer(client, private_key):
    token = make_token(private_key, iss="https://evil.example/auth/v1")
    assert client.get("/me", headers=auth(token)).status_code == 401


def test_me_rejects_bad_signature(client):
    other = ec.generate_private_key(ec.SECP256R1())
    assert client.get("/me", headers=auth(make_token(other))).status_code == 401


def test_me_rejects_garbage(client):
    assert client.get("/me", headers=auth("not-a-jwt")).status_code == 401
