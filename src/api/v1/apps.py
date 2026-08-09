from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.dependencies import DevelopmentIdentity, get_identity
from api.v1.helpers import require_app
from database import get_db
from models.entities import App
from schemas.apps import AppCreate, AppRead, AppUpdate

router = APIRouter(prefix="/apps", tags=["apps"])
Database = Annotated[Session, Depends(get_db)]
Identity = Annotated[DevelopmentIdentity, Depends(get_identity)]


@router.post(
    "", response_model=AppRead, status_code=status.HTTP_201_CREATED, operation_id="create_app"
)
def create_app(payload: AppCreate, db: Database, identity: Identity) -> App:
    if not identity.is_owner:
        raise HTTPException(status_code=403, detail="Owner session required")
    app = App(owner_id=identity.user_id, **payload.model_dump())
    db.add(app)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="App slug already exists") from error
    db.refresh(app)
    return app


@router.get("", response_model=list[AppRead], operation_id="list_apps")
def list_apps(db: Database, identity: Identity) -> list[App]:
    if not identity.is_owner:
        raise HTTPException(status_code=403, detail="Owner session required")
    return list(db.scalars(select(App).where(App.owner_id == identity.user_id).order_by(App.slug)))


@router.get("/{app_id}", response_model=AppRead, operation_id="get_app")
def get_app(app_id: str, db: Database, identity: Identity) -> App:
    identity.require_scope("db:read")
    return require_app(db, identity, app_id)


@router.patch("/{app_id}", response_model=AppRead, operation_id="update_app")
def update_app(payload: AppUpdate, app_id: str, db: Database, identity: Identity) -> App:
    if not identity.is_owner:
        raise HTTPException(status_code=403, detail="Owner session required")
    app = require_app(db, identity, app_id)
    app.name = payload.name
    db.commit()
    db.refresh(app)
    return app


@router.delete("/{app_id}", status_code=status.HTTP_204_NO_CONTENT, operation_id="delete_app")
def delete_app(app_id: str, db: Database, identity: Identity) -> Response:
    if not identity.is_owner:
        raise HTTPException(status_code=403, detail="Owner session required")
    app = require_app(db, identity, app_id)
    db.delete(app)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
