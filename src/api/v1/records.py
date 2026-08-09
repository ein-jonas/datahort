from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.dependencies import DevelopmentIdentity, get_identity
from api.v1.helpers import require_collection, require_record
from database import get_db
from models.entities import Record, Visibility
from schemas.records import RecordCreate, RecordPage, RecordRead, RecordUpdate

router = APIRouter(tags=["records"])
Database = Annotated[Session, Depends(get_db)]
Identity = Annotated[DevelopmentIdentity, Depends(get_identity)]


@router.post(
    "/apps/{app_id}/collections/{collection_slug}/records",
    response_model=RecordRead,
    status_code=status.HTTP_201_CREATED,
    operation_id="create_record",
)
def create_record(
    payload: RecordCreate,
    app_id: str,
    collection_slug: str,
    db: Database,
    identity: Identity,
) -> Record:
    identity.require_scope("db:write")
    collection = require_collection(db, identity, app_id, collection_slug)
    record = Record(
        owner_id=identity.user_id,
        collection_id=collection.id,
        **payload.model_dump(),
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Record slug already exists") from error
    db.refresh(record)
    return record


@router.get(
    "/apps/{app_id}/collections/{collection_slug}/records",
    response_model=RecordPage,
    operation_id="list_records",
)
def list_records(
    app_id: str,
    collection_slug: str,
    db: Database,
    identity: Identity,
    record_type: Annotated[str | None, Query(alias="type", max_length=100)] = None,
    slug: Annotated[str | None, Query(max_length=100)] = None,
    visibility: Visibility | None = None,
    updated_after: datetime | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> RecordPage:
    identity.require_scope("db:read")
    collection = require_collection(db, identity, app_id, collection_slug)
    filters = [
        Record.owner_id == identity.user_id,
        Record.collection_id == collection.id,
        Record.deleted_at.is_(None),
    ]
    if record_type is not None:
        filters.append(Record.type == record_type)
    if slug is not None:
        filters.append(Record.slug == slug)
    if visibility is not None:
        filters.append(Record.visibility == visibility)
    if updated_after is not None:
        filters.append(Record.updated_at > updated_after)

    if cursor is not None:
        cursor_record = db.get(Record, cursor)
        if cursor_record is not None:
            filters.append(
                or_(
                    Record.updated_at < cursor_record.updated_at,
                    and_(
                        Record.updated_at == cursor_record.updated_at,
                        Record.id < cursor_record.id,
                    ),
                )
            )

    records = list(
        db.scalars(
            select(Record)
            .where(*filters)
            .order_by(Record.updated_at.desc(), Record.id.desc())
            .limit(limit + 1)
        )
    )
    has_more = len(records) > limit
    items = records[:limit]
    return RecordPage(items=items, next_cursor=items[-1].id if has_more else None)


@router.get("/records/{record_id}", response_model=RecordRead, operation_id="get_record")
def get_record(record_id: str, db: Database, identity: Identity) -> Record:
    identity.require_scope("db:read")
    return require_record(db, identity, record_id)


@router.patch("/records/{record_id}", response_model=RecordRead, operation_id="update_record")
def update_record(
    payload: RecordUpdate, record_id: str, db: Database, identity: Identity
) -> Record:
    identity.require_scope("db:write")
    record = require_record(db, identity, record_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(record, field, value)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Record slug already exists") from error
    db.refresh(record)
    return record


@router.delete(
    "/records/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="delete_record",
)
def delete_record(record_id: str, db: Database, identity: Identity) -> Response:
    identity.require_scope("db:write")
    record = require_record(db, identity, record_id)
    record.deleted_at = datetime.now(UTC)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
