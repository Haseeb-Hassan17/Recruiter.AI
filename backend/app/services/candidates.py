"""Candidate business logic. Routes stay thin; all rules live here."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.candidate import Candidate, Resume
from app.schemas.candidate import CandidateCreate, CandidateUpdate


class CandidateNotFound(Exception):
    pass


class DuplicateEmail(Exception):
    """Another candidate already uses this email (case-insensitive)."""

    def __init__(self, existing_id: uuid.UUID | None = None):
        super().__init__("A candidate with this email already exists")
        self.existing_id = existing_id


async def _find_by_email(
    db: AsyncSession, email: str, exclude_id: uuid.UUID | None = None
) -> Candidate | None:
    stmt = select(Candidate).where(func.lower(Candidate.email) == email.lower())
    if exclude_id:
        stmt = stmt.where(Candidate.id != exclude_id)
    return await db.scalar(stmt.limit(1))


async def create_candidate(db: AsyncSession, data: CandidateCreate) -> Candidate:
    if data.email and (existing := await _find_by_email(db, data.email)):
        raise DuplicateEmail(existing.id)
    candidate = Candidate(**data.model_dump())
    db.add(candidate)
    try:
        await db.commit()
    except IntegrityError:
        # Lost a race with a concurrent insert; the unique index is the final guard.
        await db.rollback()
        raise DuplicateEmail() from None
    await db.refresh(candidate)
    return candidate


async def list_candidates(
    db: AsyncSession, *, search: str | None = None, limit: int = 50, offset: int = 0
) -> tuple[list[Candidate], int]:
    stmt = select(Candidate)
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        stmt = stmt.where(
            or_(
                Candidate.full_name.ilike(pattern, escape="\\"),
                Candidate.email.ilike(pattern, escape="\\"),
            )
        )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = await db.scalars(
        stmt.order_by(Candidate.created_at.desc(), Candidate.id).limit(limit).offset(offset)
    )
    return list(rows), total


async def get_candidate(db: AsyncSession, candidate_id: uuid.UUID) -> Candidate:
    candidate = await db.get(Candidate, candidate_id)
    if candidate is None:
        raise CandidateNotFound
    return candidate


async def update_candidate(
    db: AsyncSession, candidate_id: uuid.UUID, data: CandidateUpdate
) -> Candidate:
    candidate = await get_candidate(db, candidate_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("full_name", "x") is None:
        changes.pop("full_name")  # full_name is NOT NULL
    new_email = changes.get("email")
    if new_email and (existing := await _find_by_email(db, new_email, exclude_id=candidate.id)):
        raise DuplicateEmail(existing.id)
    for field, value in changes.items():
        setattr(candidate, field, value)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise DuplicateEmail() from None
    await db.refresh(candidate)
    return candidate


async def list_resumes(db: AsyncSession, candidate_id: uuid.UUID) -> list[Resume]:
    rows = await db.scalars(
        select(Resume).where(Resume.candidate_id == candidate_id).order_by(Resume.version.desc())
    )
    return list(rows)


async def delete_candidate(db: AsyncSession, candidate_id: uuid.UUID) -> list[str]:
    """Hard-delete a candidate (resume rows cascade). Returns storage paths to clean up."""
    candidate = await get_candidate(db, candidate_id)
    paths = [r.storage_path for r in await list_resumes(db, candidate_id)]
    await db.delete(candidate)
    await db.commit()
    return paths
