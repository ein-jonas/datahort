from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from datahort.schemas.common import validate_slug


class CollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    schema_data: dict[str, Any] | None = None

    @field_validator("name")
    @classmethod
    def name_is_safe(cls, value: str) -> str:
        return validate_slug(value)


class CollectionUpdate(BaseModel):
    schema_data: dict[str, Any] | None = None


class CollectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    app_id: str
    name: str
    schema_data: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
