from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from datahort.schemas.common import validate_slug


class AppCreate(BaseModel):
    slug: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=255)

    @field_validator("slug")
    @classmethod
    def slug_is_safe(cls, value: str) -> str:
        return validate_slug(value)


class AppUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class AppRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    slug: str
    name: str
    created_at: datetime
    updated_at: datetime
