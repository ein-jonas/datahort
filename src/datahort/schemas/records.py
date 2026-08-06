from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from datahort.models.entities import Visibility
from datahort.schemas.common import validate_slug


class RecordCreate(BaseModel):
    type: str = Field(min_length=1, max_length=100)
    slug: str | None = Field(default=None, min_length=1, max_length=100)
    attributes: dict[str, Any] = Field(default_factory=dict)
    visibility: Visibility = Visibility.PRIVATE

    @field_validator("type", "slug")
    @classmethod
    def identifiers_are_safe(cls, value: str | None) -> str | None:
        return validate_slug(value) if value is not None else None


class RecordUpdate(BaseModel):
    type: str | None = Field(default=None, min_length=1, max_length=100)
    slug: str | None = Field(default=None, min_length=1, max_length=100)
    attributes: dict[str, Any] | None = None
    visibility: Visibility | None = None

    @field_validator("type", "slug")
    @classmethod
    def identifiers_are_safe(cls, value: str | None) -> str | None:
        return validate_slug(value) if value is not None else None


class RecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    collection_id: str
    type: str
    slug: str | None
    attributes: dict[str, Any]
    visibility: Visibility
    created_at: datetime
    updated_at: datetime


class RecordPage(BaseModel):
    items: list[RecordRead]
    next_cursor: str | None
