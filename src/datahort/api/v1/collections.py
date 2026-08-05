from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from datahort.api.dependencies import DevelopmentIdentity, get_identity
from datahort.api.v1.helpers import require_app, require_collection
from datahort.database import get_db
from datahort.models import Collection
from datahort.schemas.collections import CollectionCreate, CollectionRead, CollectionUpdate

router = APIRouter(prefix="/apps/{app_id}/collections", tags=["collections"])
Database = Annotated[Session, Depends(get_db)]
Identity = Annotated[DevelopmentIdentity, Depends(get_identity)]


@router.post("", response_model=CollectionRead, status_code=status.HTTP_201_CREATED)
def create_collection(
    payload: CollectionCreate, app_id: str, db: Database, identity: Identity
) -> Collection:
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


@router.get("", response_model=list[CollectionRead])
def list_collections(app_id: str, db: Database, identity: Identity) -> list[Collection]:
    require_app(db, identity, app_id)
    return list(
        db.scalars(select(Collection).where(Collection.app_id == app_id).order_by(Collection.name))
    )


@router.get("/{collection_name}", response_model=CollectionRead)
def get_collection(
    collection_name: str, app_id: str, db: Database, identity: Identity
) -> Collection:
    return require_collection(db, identity, app_id, collection_name)


@router.patch("/{collection_name}", response_model=CollectionRead)
def update_collection(
    payload: CollectionUpdate,
    collection_name: str,
    app_id: str,
    db: Database,
    identity: Identity,
) -> Collection:
    collection = require_collection(db, identity, app_id, collection_name)
    collection.schema_data = payload.schema_data
    db.commit()
    db.refresh(collection)
    return collection


@router.delete("/{collection_name}", status_code=status.HTTP_204_NO_CONTENT)
def delete_collection(
    collection_name: str, app_id: str, db: Database, identity: Identity
) -> Response:
    collection = require_collection(db, identity, app_id, collection_name)
    db.delete(collection)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
