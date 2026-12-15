"""Pydantic schemas for candidates and resumes. Mirrors the DB constraints."""

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class _CandidateFields(BaseModel):
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=200)
    profile_notes: str | None = Field(default=None, max_length=10000)

    @field_validator("phone", "location", "profile_notes")
    @classmethod
    def _clean(cls, value: str | None) -> str | None:
        return _blank_to_none(value)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, value: str | None) -> str | None:
        # Normalised to lowercase so duplicate detection is case-insensitive.
        # "" from an empty form field means "no email".
        value = _blank_to_none(value)
        if value is None:
            return None
        value = value.lower()
        if not _EMAIL_RE.match(value):
            raise ValueError("invalid email address")
        return value


def _strip_name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("full_name must not be blank")
    return value


class CandidateCreate(_CandidateFields):
    full_name: str = Field(max_length=200)

    _clean_name = field_validator("full_name")(_strip_name)


class CandidateUpdate(_CandidateFields):
    """Partial update: only fields present in the request body are changed."""

    full_name: str | None = Field(default=None, max_length=200)

    @field_validator("full_name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        return None if value is None else _strip_name(value)


class CandidateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str | None
    phone: str | None
    location: str | None
    profile_notes: str | None
    created_at: datetime
    updated_at: datetime


class CandidateList(BaseModel):
    items: list[CandidateOut]
    total: int


class ResumeOut(BaseModel):
    """Resume metadata. extracted_text is only returned by ResumeDetail."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    candidate_id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size_bytes: int | None
    checksum: str | None
    version: int
    processing_status: str
    has_text: bool
    created_at: datetime


class ResumeDetail(ResumeOut):
    extracted_text: str | None


class CandidateDetail(CandidateOut):
    resumes: list[ResumeOut]


class SignedUrlOut(BaseModel):
    url: str
    expires_in: int
