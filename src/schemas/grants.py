from datetime import datetime

from pydantic import BaseModel, ConfigDict


class GrantOriginRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    origin: str
    scopes: list[str]


class GrantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    app_id: str
    app_name: str
    app_url: str
    callback_url: str
    access_mode: str
    scopes: list[str]
    origins: list[GrantOriginRead]
    max_storage_bytes: int | None
    created_at: datetime
    revoked_at: datetime | None
