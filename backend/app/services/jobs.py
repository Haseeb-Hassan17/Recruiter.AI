"""Job business logic. Routes stay thin; all rules live here."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job import Job
from app.schemas.job import JobCreate, JobUpdate


class JobNotFound(Exception):
    pass


class InvalidStatusTransition(Exception):
    def __init__(self, current: str, target: str):
        super().__init__(f"Cannot change status from '{current}' to '{target}'")
        self.current = current
        self.target = target


class JobArchived(Exception):
    """Archived jobs are read-only."""


# Allowed status moves. 'archived' is terminal (soft delete).
TRANSITIONS: dict[str, set[str]] = {
    "draft": {"published", "archived"},
    "published": {"paused", "closed", "archived"},
    "paused": {"published", "closed", "archived"},
    "closed": {"published", "archived"},
    "archived": set(),
}


async def create_job(db: AsyncSession, data: JobCreate, user_id: uuid.UUID) -> Job:
    job = Job(**data.model_dump(), created_by=user_id, status="draft")
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


async def list_jobs(
    db: AsyncSession,
    *,
    status: str | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Job], int]:
    stmt = select(Job)
    if status:
        stmt = stmt.where(Job.status == status)
    else:
        stmt = stmt.where(Job.status != "archived")  # hide archived unless asked
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(Job.title.ilike(f"%{escaped}%", escape="\\"))

    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = await db.scalars(
        stmt.order_by(Job.created_at.desc(), Job.id).limit(limit).offset(offset)
    )
    return list(rows), total


async def get_job(db: AsyncSession, job_id: uuid.UUID) -> Job:
    job = await db.get(Job, job_id)
    if job is None:
        raise JobNotFound
    return job


async def update_job(db: AsyncSession, job_id: uuid.UUID, data: JobUpdate) -> Job:
    job = await get_job(db, job_id)
    if job.status == "archived":
        raise JobArchived
    changes = data.model_dump(exclude_unset=True)
    if changes.get("title", "x") is None:
        changes.pop("title")  # title is NOT NULL
    for field, value in changes.items():
        setattr(job, field, value)

    if (
        job.experience_min is not None
        and job.experience_max is not None
        and job.experience_min > job.experience_max
    ):
        raise ValueError("experience_min must be <= experience_max")

    await db.commit()
    await db.refresh(job)
    return job


async def change_status(db: AsyncSession, job_id: uuid.UUID, target: str) -> Job:
    job = await get_job(db, job_id)
    if target not in TRANSITIONS[job.status]:
        raise InvalidStatusTransition(job.status, target)
    job.status = target
    await db.commit()
    await db.refresh(job)
    return job


async def archive_job(db: AsyncSession, job_id: uuid.UUID) -> Job:
    return await change_status(db, job_id, "archived")
