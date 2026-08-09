from datetime import datetime

from pydantic import BaseModel, ConfigDict


class GrantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    app_id: str
    app_name: str
    app_url: str
    callback_url: str
    access_mode: str
    scopes: list[str]
    allowed_origins: list[str]
    max_file_size: int | None
    created_at: datetime
    revoked_at: datetime | None
