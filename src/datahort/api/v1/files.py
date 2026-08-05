from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from fastapi import File as UploadField
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from datahort.api.dependencies import DevelopmentIdentity, get_identity
from datahort.api.v1.helpers import require_app, require_record
from datahort.config import Settings, get_settings
from datahort.database import get_db
from datahort.models import File
from datahort.schemas.files import FileRead
from datahort.services.file_storage import normalize_logical_path, store_upload

router = APIRouter(tags=["files"])
Database = Annotated[Session, Depends(get_db)]
Identity = Annotated[DevelopmentIdentity, Depends(get_identity)]
Configuration = Annotated[Settings, Depends(get_settings)]


def require_file(db: Session, identity: DevelopmentIdentity, file_id: str) -> File:
    file = db.scalar(
        select(File)
        .join(File.app)
        .where(
            File.id == file_id,
            File.owner_id == identity.user_id,
            File.deleted_at.is_(None),
            File.app.has(slug=identity.app_slug),
        )
    )
    if file is None:
        raise HTTPException(status_code=404, detail="File not found")
    return file


@router.post("/apps/{app_id}/files", response_model=FileRead, status_code=status.HTTP_201_CREATED)
async def upload_file(
    app_id: str,
    db: Database,
    identity: Identity,
    settings: Configuration,
    upload: Annotated[UploadFile, UploadField()],
    logical_path: Annotated[str | None, Form()] = None,
    record_id: Annotated[str | None, Form()] = None,
) -> File:
    require_app(db, identity, app_id)
    if record_id is not None:
        record = require_record(db, identity, record_id)
        if record.collection.app_id != app_id:
            raise HTTPException(status_code=422, detail="Record belongs to another app")

    original_name = Path(upload.filename or "file").name
    normalized_path = normalize_logical_path(logical_path or original_name)
    storage_name, size, checksum = await store_upload(
        upload, settings.file_storage_path, settings.max_upload_bytes
    )
    file = File(
        owner_id=identity.user_id,
        app_id=app_id,
        record_id=record_id,
        original_name=original_name,
        logical_path=normalized_path,
        storage_name=storage_name,
        mime_type=upload.content_type or "application/octet-stream",
        size_bytes=size,
        checksum=checksum,
    )
    db.add(file)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        (settings.file_storage_path / storage_name).unlink(missing_ok=True)
        raise HTTPException(status_code=409, detail="logical_path already exists") from error
    db.refresh(file)
    return file


@router.get("/files/{file_id}", response_model=FileRead)
def get_file(file_id: str, db: Database, identity: Identity) -> File:
    return require_file(db, identity, file_id)


@router.get("/files/{file_id}/content", response_class=FileResponse)
def download_file(
    file_id: str, db: Database, identity: Identity, settings: Configuration
) -> FileResponse:
    file = require_file(db, identity, file_id)
    path = settings.file_storage_path / file.storage_name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Stored file content not found")
    return FileResponse(path, media_type=file.mime_type, filename=file.original_name)


@router.delete("/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(file_id: str, db: Database, identity: Identity) -> None:
    file = require_file(db, identity, file_id)
    file.deleted_at = datetime.now(UTC)
    db.commit()
