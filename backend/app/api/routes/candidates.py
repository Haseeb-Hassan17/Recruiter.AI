"""Candidate + resume endpoints. All require an authenticated HR user."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.schemas.candidate import (
    CandidateCreate,
    CandidateDetail,
    CandidateList,
    CandidateOut,
    CandidateUpdate,
    ResumeDetail,
    ResumeOut,
    SignedUrlOut,
)
from app.services import candidates as service
from app.services import resumes as resume_service
from app.services.storage import StorageError, StorageNotConfigured, SupabaseStorage, get_storage

router = APIRouter(
    prefix="/candidates", tags=["candidates"], dependencies=[Depends(get_current_user)]
)

DB = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[SupabaseStorage, Depends(get_storage)]

_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Candidate not found")


def _storage_http_error(exc: StorageError) -> HTTPException:
    if isinstance(exc, StorageNotConfigured):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "File storage is not configured")
    return HTTPException(status.HTTP_502_BAD_GATEWAY, "File storage error, please retry")


def _duplicate_email(_: service.DuplicateEmail) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, "A candidate with this email already exists")


@router.post("", response_model=CandidateOut, status_code=status.HTTP_201_CREATED)
async def create_candidate(body: CandidateCreate, db: DB):
    try:
        return await service.create_candidate(db, body)
    except service.DuplicateEmail as exc:
        raise _duplicate_email(exc) from None


@router.get("", response_model=CandidateList)
async def list_candidates(
    db: DB,
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = await service.list_candidates(db, search=q, limit=limit, offset=offset)
    return CandidateList(items=items, total=total)


@router.get("/{candidate_id}", response_model=CandidateDetail)
async def get_candidate(candidate_id: uuid.UUID, db: DB):
    try:
        candidate = await service.get_candidate(db, candidate_id)
    except service.CandidateNotFound:
        raise _NOT_FOUND from None
    resumes = await service.list_resumes(db, candidate_id)
    return CandidateDetail(
        **CandidateOut.model_validate(candidate).model_dump(),
        resumes=[ResumeOut.model_validate(r) for r in resumes],
    )


@router.patch("/{candidate_id}", response_model=CandidateOut)
async def update_candidate(candidate_id: uuid.UUID, body: CandidateUpdate, db: DB):
    try:
        return await service.update_candidate(db, candidate_id, body)
    except service.CandidateNotFound:
        raise _NOT_FOUND from None
    except service.DuplicateEmail as exc:
        raise _duplicate_email(exc) from None


@router.delete("/{candidate_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_candidate(candidate_id: uuid.UUID, db: DB, storage: Storage):
    """Hard delete: removes the candidate, their resume rows and stored files."""
    try:
        paths = await service.delete_candidate(db, candidate_id)
    except service.CandidateNotFound:
        raise _NOT_FOUND from None
    try:
        await resume_service.delete_objects(storage, paths)
    except StorageError:
        pass  # DB is source of truth; orphan cleanup is best effort (and logged)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- resumes


@router.post(
    "/{candidate_id}/resumes", response_model=ResumeOut, status_code=status.HTTP_201_CREATED
)
async def upload_resume(
    candidate_id: uuid.UUID, db: DB, storage: Storage, file: Annotated[UploadFile, File()]
):
    # Read at most limit+1 bytes so an oversized upload can't exhaust memory.
    data = await file.read(resume_service.MAX_RESUME_BYTES + 1)
    try:
        return await resume_service.upload_resume(db, storage, candidate_id, file.filename, data)
    except service.CandidateNotFound:
        raise _NOT_FOUND from None
    except resume_service.InvalidResume as exc:
        code = (
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
            if "larger" in str(exc)
            else status.HTTP_422_UNPROCESSABLE_ENTITY
        )
        raise HTTPException(code, str(exc)) from None
    except resume_service.DuplicateResume:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This exact file was already uploaded for this candidate"
        ) from None
    except StorageError as exc:
        raise _storage_http_error(exc) from None


@router.get("/{candidate_id}/resumes/{resume_id}", response_model=ResumeDetail)
async def get_resume(candidate_id: uuid.UUID, resume_id: uuid.UUID, db: DB):
    try:
        return await resume_service.get_resume(db, candidate_id, resume_id)
    except resume_service.ResumeNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resume not found") from None


@router.get("/{candidate_id}/resumes/{resume_id}/download", response_model=SignedUrlOut)
async def resume_download_url(candidate_id: uuid.UUID, resume_id: uuid.UUID, db: DB, storage: Storage):
    """Returns a short-lived signed URL; the browser downloads straight from Storage."""
    ttl = get_settings().signed_url_ttl_seconds
    try:
        url = await resume_service.download_url(db, storage, candidate_id, resume_id, ttl)
    except resume_service.ResumeNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resume not found") from None
    except StorageError as exc:
        raise _storage_http_error(exc) from None
    return SignedUrlOut(url=url, expires_in=ttl)
