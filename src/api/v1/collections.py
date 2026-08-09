from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.dependencies import DevelopmentIdentity, get_identity
from api.v1.helpers import require_app, require_collection
from database import get_db
from models.entities import Collection
from schemas.collections import CollectionCreate, CollectionRead, CollectionUpdate

router = APIRouter(prefix="/apps/{app_id}/collections", tags=["collections"])
Database = Annotated[Session, Depends(get_db)]
Identity = Annotated[DevelopmentIdentity, Depends(get_identity)]


@router.post(
    "",
    response_model=CollectionRead,
    status_code=status.HTTP_201_CREATED,
    operation_id="create_collection",
)
def create_collection(
    payload: CollectionCreate, app_id: str, db: Database, identity: Identity
) -> Collection:
    identity.require_scope("db:write")
    require_app(db, identity, app_id)
    collection = Collection(app_id=app_id, **payload.model_dump())
    db.add(collection)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Collection already exists") from error
    db.refresh(collection)
    return collection


@router.get("", response_model=list[CollectionRead], operation_id="list_collections")
def list_collections(
    app_id: str,
    db: Database,
    identity: Identity,
    collection_type: Annotated[str | None, Query(alias="type", max_length=100)] = None,
) -> list[Collection]:
    identity.require_scope("db:read")
    require_app(db, identity, app_id)
    query = select(Collection).where(Collection.app_id == app_id)
    if collection_type is not None:
        query = query.where(Collection.type == collection_type)
    return list(db.scalars(query.order_by(Collection.slug)))


@router.get("/{collection_slug}", response_model=CollectionRead, operation_id="get_collection")
def get_collection(
    collection_slug: str, app_id: str, db: Database, identity: Identity
) -> Collection:
    identity.require_scope("db:read")
    return require_collection(db, identity, app_id, collection_slug)


@router.patch("/{collection_slug}", response_model=CollectionRead, operation_id="update_collection")
def update_collection(
    payload: CollectionUpdate,
    collection_slug: str,
    app_id: str,
    db: Database,
    identity: Identity,
) -> Collection:
    identity.require_scope("db:write")
    collection = require_collection(db, identity, app_id, collection_slug)
    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(collection, field, value)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Collection slug already exists") from error
    db.refresh(collection)
    return collection


@router.delete(
    "/{collection_slug}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="delete_collection",
)
def delete_collection(
    collection_slug: str, app_id: str, db: Database, identity: Identity
) -> Response:
    identity.require_scope("db:write")
    collection = require_collection(db, identity, app_id, collection_slug)
    db.delete(collection)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
