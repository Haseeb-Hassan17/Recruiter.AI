"""Jobs CRUD endpoints. All require an authenticated HR user."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import CurrentUser, get_current_user
from app.db.session import get_db
from app.schemas.job import JobCreate, JobList, JobOut, JobStatus, JobStatusChange, JobUpdate
from app.services import jobs as service

router = APIRouter(prefix="/jobs", tags=["jobs"], dependencies=[Depends(get_current_user)])

DB = Annotated[AsyncSession, Depends(get_db)]
User = Annotated[CurrentUser, Depends(get_current_user)]


def _user_uuid(user: CurrentUser) -> uuid.UUID:
    try:
        return uuid.UUID(user.id)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid user id in token") from None


@router.post("", response_model=JobOut, status_code=status.HTTP_201_CREATED)
async def create_job(body: JobCreate, db: DB, user: User):
    return await service.create_job(db, body, _user_uuid(user))


@router.get("", response_model=JobList)
async def list_jobs(
    db: DB,
    status_filter: Annotated[JobStatus | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = await service.list_jobs(
        db, status=status_filter, search=q, limit=limit, offset=offset
    )
    return JobList(items=items, total=total)


@router.get("/{job_id}", response_model=JobOut)
async def get_job(job_id: uuid.UUID, db: DB):
    try:
        return await service.get_job(db, job_id)
    except service.JobNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found") from None


@router.patch("/{job_id}", response_model=JobOut)
async def update_job(job_id: uuid.UUID, body: JobUpdate, db: DB):
    try:
        return await service.update_job(db, job_id, body)
    except service.JobNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found") from None
    except service.JobArchived:
        raise HTTPException(status.HTTP_409_CONFLICT, "Archived jobs cannot be edited") from None
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None


@router.post("/{job_id}/status", response_model=JobOut)
async def change_job_status(job_id: uuid.UUID, body: JobStatusChange, db: DB):
    try:
        return await service.change_status(db, job_id, body.status)
    except service.JobNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found") from None
    except service.InvalidStatusTransition as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_job(job_id: uuid.UUID, db: DB):
    """Soft delete: the job is archived, never removed (applications reference it)."""
    try:
        await service.archive_job(db, job_id)
    except service.JobNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found") from None
    except service.InvalidStatusTransition:
        pass  # already archived: DELETE is idempotent
    return Response(status_code=status.HTTP_204_NO_CONTENT)
