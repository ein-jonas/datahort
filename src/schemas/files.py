from datetime import datetime

from pydantic import BaseModel, ConfigDict, computed_field


class FileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    app_id: str
    record_id: str | None
    original_name: str
    logical_path: str
    mime_type: str
    size_bytes: int
    checksum: str
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def reference(self) -> str:
        return f"datahort-file://{self.id}"
