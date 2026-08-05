from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from datahort.models.entities import Visibility


class RecordCreate(BaseModel):
    type: str = Field(min_length=1, max_length=100)
    key: str | None = Field(default=None, max_length=255)
    data: dict[str, Any]
    visibility: Visibility = Visibility.PRIVATE


class RecordUpdate(BaseModel):
    type: str | None = Field(default=None, min_length=1, max_length=100)
    key: str | None = Field(default=None, max_length=255)
    data: dict[str, Any] | None = None
    visibility: Visibility | None = None


class RecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    collection_id: str
    type: str
    key: str | None
    data: dict[str, Any]
    visibility: Visibility
    created_at: datetime
    updated_at: datetime


class RecordPage(BaseModel):
    items: list[RecordRead]
    next_cursor: str | None
