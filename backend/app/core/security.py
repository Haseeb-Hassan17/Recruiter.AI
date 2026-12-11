"""Supabase JWT verification and the `get_current_user` dependency.

Supabase signs access tokens with an asymmetric key; the public keys are
published at SUPABASE_JWKS_URL. We never see the private key, so we can only
*verify* tokens, never forge them.
"""

import logging
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from pydantic import BaseModel

from app.core.config import get_settings

logger = logging.getLogger(__name__)

ALLOWED_ALGORITHMS = ["ES256", "RS256"]
_bearer = HTTPBearer(auto_error=False)


class CurrentUser(BaseModel):
    id: str
    email: str | None = None
    role: str | None = None


@lru_cache
def get_jwks_client() -> PyJWKClient:
    # PyJWKClient caches fetched keys, so the network is hit rarely.
    return PyJWKClient(get_settings().supabase_jwks_url, cache_keys=True)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def decode_token(token: str) -> dict:
    settings = get_settings()
    try:
        signing_key = get_jwks_client().get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=ALLOWED_ALGORITHMS,
            audience="authenticated",
            issuer=f"{settings.supabase_url.rstrip('/')}/auth/v1",
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWKClientError:
        logger.exception("could not fetch signing keys")
        raise _unauthorized("Unable to verify token") from None
    except jwt.InvalidTokenError as exc:
        logger.info("invalid token: %s", exc)
        raise _unauthorized("Invalid or expired token") from None


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    if credentials is None:
        raise _unauthorized("Missing bearer token")
    claims = decode_token(credentials.credentials)
    return CurrentUser(
        id=claims["sub"], email=claims.get("email"), role=claims.get("role")
    )
