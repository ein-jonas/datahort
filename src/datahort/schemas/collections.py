from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from datahort.schemas.common import validate_slug


class CollectionCreate(BaseModel):
    slug: str = Field(min_length=1, max_length=100)
    type: str = Field(min_length=1, max_length=100)
    attributes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("slug", "type")
    @classmethod
    def identifiers_are_safe(cls, value: str) -> str:
        return validate_slug(value)


class CollectionUpdate(BaseModel):
    slug: str | None = Field(default=None, min_length=1, max_length=100)
    type: str | None = Field(default=None, min_length=1, max_length=100)
    attributes: dict[str, Any] | None = None

    @field_validator("slug", "type")
    @classmethod
    def identifiers_are_safe(cls, value: str | None) -> str | None:
        return validate_slug(value) if value is not None else None


class CollectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    app_id: str
    slug: str
    type: str
    attributes: dict[str, Any]
    created_at: datetime
    updated_at: datetime
