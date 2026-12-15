"""Supabase Storage client (private `resumes` bucket) using the service-role key.

Files are never public: downloads go through short-lived signed URLs.
Routes depend on `get_storage`, so tests can swap in a fake.
"""

import logging
from urllib.parse import quote

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class StorageError(Exception):
    """Storage call failed (network or Supabase error)."""


class StorageNotConfigured(StorageError):
    """SUPABASE_SERVICE_ROLE_KEY is missing."""


class SupabaseStorage:
    def __init__(self, base_url: str, service_key: str, bucket: str, timeout: float = 30.0):
        self._base = base_url.rstrip("/") + "/storage/v1"
        self._bucket = bucket
        self._key = service_key
        self._timeout = timeout
        self._transport: httpx.AsyncBaseTransport | None = None  # tests inject a mock

    def _headers(self) -> dict[str, str]:
        if not self._key:
            raise StorageNotConfigured("SUPABASE_SERVICE_ROLE_KEY is not set")
        return {"Authorization": f"Bearer {self._key}", "apikey": self._key}

    def _object_url(self, path: str) -> str:
        return f"{self._base}/object/{self._bucket}/{quote(path)}"

    async def _request(
        self, method: str, url: str, extra_headers: dict[str, str] | None = None, **kwargs
    ) -> httpx.Response:
        headers = {**self._headers(), **(extra_headers or {})}
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                response = await client.request(method, url, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            logger.exception("storage request failed")
            raise StorageError("Storage is unreachable") from exc
        if response.status_code >= 400:
            logger.error("storage error %s: %s", response.status_code, response.text[:300])
            raise StorageError(f"Storage returned {response.status_code}")
        return response

    async def upload(self, path: str, data: bytes, content_type: str) -> None:
        # x-upsert=false: never silently overwrite an existing object.
        await self._request(
            "POST",
            self._object_url(path),
            content=data,
            extra_headers={"Content-Type": content_type, "x-upsert": "false"},
        )

    async def delete(self, path: str) -> None:
        await self._request("DELETE", self._object_url(path))

    async def signed_url(self, path: str, expires_in: int, download_as: str | None = None) -> str:
        response = await self._request(
            "POST",
            f"{self._base}/object/sign/{self._bucket}/{quote(path)}",
            json={"expiresIn": expires_in},
        )
        signed = response.json().get("signedURL")
        if not signed:
            raise StorageError("Storage did not return a signed URL")
        url = f"{self._base}{signed}"
        if download_as:
            url += f"&download={quote(download_as)}"
        return url


def get_storage() -> SupabaseStorage:
    s = get_settings()
    return SupabaseStorage(s.supabase_url, s.supabase_service_role_key, s.resumes_bucket)
