"""Resume upload: validate, checksum, store in Supabase Storage, save metadata, extract text."""

import asyncio
import hashlib
import io
import logging
import re
import uuid
import zipfile

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.candidate import Resume
from app.services import candidates as candidate_service
from app.services.storage import StorageError, SupabaseStorage
from app.services.text_extraction import DOCX_MIME, PDF_MIME, ExtractionError, extract_text

logger = logging.getLogger(__name__)

MAX_RESUME_BYTES = 10 * 1024 * 1024  # matches the bucket's file_size_limit
EXTENSION_TO_MIME = {".pdf": PDF_MIME, ".docx": DOCX_MIME}
MIME_TO_EXTENSION = {v: k for k, v in EXTENSION_TO_MIME.items()}


class ResumeNotFound(Exception):
    pass


class InvalidResume(Exception):
    """Rejected file (wrong type, empty, too large, content doesn't match type)."""


class DuplicateResume(Exception):
    """Exact same file (checksum) already uploaded for this candidate."""


def _safe_filename(name: str | None) -> str:
    # Keep only the basename and printable characters; it is metadata, never a path.
    name = (name or "").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^\w.\- ()]", "_", name).strip()
    return name[:200] or "resume"


def detect_mime(filename: str, data: bytes) -> str:
    """Validate extension AND file content (magic bytes), not just the client's claim."""
    if not data:
        raise InvalidResume("File is empty")
    if len(data) > MAX_RESUME_BYTES:
        raise InvalidResume("File is larger than 10 MB")
    dot = filename.rfind(".")
    ext = filename[dot:].lower() if dot != -1 else ""
    mime = EXTENSION_TO_MIME.get(ext)
    if mime is None:
        raise InvalidResume("Only PDF and DOCX files are accepted")
    if mime == PDF_MIME:
        if not data.lstrip()[:5] == b"%PDF-":
            raise InvalidResume("File is not a valid PDF")
    else:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise InvalidResume("File is not a valid DOCX")
        except zipfile.BadZipFile:
            raise InvalidResume("File is not a valid DOCX") from None
    return mime


async def upload_resume(
    db: AsyncSession,
    storage: SupabaseStorage,
    candidate_id: uuid.UUID,
    filename: str | None,
    data: bytes,
) -> Resume:
    await candidate_service.get_candidate(db, candidate_id)  # 404 early

    filename = _safe_filename(filename)
    mime = detect_mime(filename, data)
    checksum = hashlib.sha256(data).hexdigest()

    duplicate = await db.scalar(
        select(Resume.id).where(Resume.candidate_id == candidate_id, Resume.checksum == checksum)
    )
    if duplicate:
        raise DuplicateResume

    next_version = (
        await db.scalar(
            select(func.coalesce(func.max(Resume.version), 0)).where(
                Resume.candidate_id == candidate_id
            )
        )
        or 0
    ) + 1

    resume_id = uuid.uuid4()
    # Server-generated path: user-supplied names never reach the storage key.
    path = f"candidates/{candidate_id}/{resume_id}{MIME_TO_EXTENSION[mime]}"

    await storage.upload(path, data, mime)  # may raise StorageError -> nothing saved

    resume = Resume(
        id=resume_id,
        candidate_id=candidate_id,
        storage_path=path,
        original_filename=filename,
        mime_type=mime,
        file_size_bytes=len(data),
        checksum=checksum,
        version=next_version,
        processing_status="extracting",
    )
    db.add(resume)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        await _best_effort_delete(storage, path)
        raise DuplicateResume from None
    except Exception:
        await db.rollback()
        await _best_effort_delete(storage, path)  # don't leave orphan files
        raise

    await _extract_into(db, resume, data)
    await db.refresh(resume)
    return resume


async def _extract_into(db: AsyncSession, resume: Resume, data: bytes) -> None:
    """Fill extracted_text. A parse failure must not lose the upload: mark it instead."""
    try:
        text = await asyncio.to_thread(extract_text, data, resume.mime_type)
    except ExtractionError as exc:
        logger.warning("text extraction failed for %s: %s", resume.id, exc)
        resume.processing_status = "failed"
    else:
        resume.extracted_text = text or None
        # Empty text usually means a scanned/image-only file: a human should look.
        resume.processing_status = "completed" if text else "needs_review"
    await db.commit()


async def _best_effort_delete(storage: SupabaseStorage, path: str) -> None:
    try:
        await storage.delete(path)
    except StorageError:
        logger.error("could not clean up orphaned object %s", path)


async def get_resume(db: AsyncSession, candidate_id: uuid.UUID, resume_id: uuid.UUID) -> Resume:
    resume = await db.get(Resume, resume_id)
    if resume is None or resume.candidate_id != candidate_id:
        raise ResumeNotFound
    return resume


async def download_url(
    db: AsyncSession,
    storage: SupabaseStorage,
    candidate_id: uuid.UUID,
    resume_id: uuid.UUID,
    expires_in: int,
) -> str:
    resume = await get_resume(db, candidate_id, resume_id)
    return await storage.signed_url(
        resume.storage_path, expires_in, download_as=resume.original_filename
    )


async def delete_objects(storage: SupabaseStorage, paths: list[str]) -> None:
    for path in paths:
        await _best_effort_delete(storage, path)
