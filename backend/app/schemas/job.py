"""Pydantic schemas for jobs. Mirrors the DB check constraints."""

import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EmploymentType = Literal["full_time", "part_time", "contract", "internship", "temporary"]
JobStatus = Literal["draft", "published", "paused", "closed", "archived"]


class _JobFields(BaseModel):
    description: str | None = None
    department: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    employment_type: EmploymentType | None = None
    experience_min: int | None = Field(default=None, ge=0, le=60)
    experience_max: int | None = Field(default=None, ge=0, le=60)

    @model_validator(mode="after")
    def _check_experience_range(self) -> Self:
        lo, hi = self.experience_min, self.experience_max
        if lo is not None and hi is not None and lo > hi:
            raise ValueError("experience_min must be <= experience_max")
        return self


def _strip_title(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("title must not be blank")
    return value


class JobCreate(_JobFields):
    title: str = Field(max_length=200)

    _clean_title = field_validator("title")(_strip_title)


class JobUpdate(_JobFields):
    """Partial update: only fields present in the request body are changed."""

    title: str | None = Field(default=None, max_length=200)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str | None) -> str | None:
        return None if value is None else _strip_title(value)


class JobStatusChange(BaseModel):
    status: JobStatus


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_by: uuid.UUID
    title: str
    description: str | None
    department: str | None
    location: str | None
    employment_type: str | None
    experience_min: int | None
    experience_max: int | None
    status: str
    created_at: datetime
    updated_at: datetime


class JobList(BaseModel):
    items: list[JobOut]
    total: int
