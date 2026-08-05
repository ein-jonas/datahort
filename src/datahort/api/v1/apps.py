from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from datahort.api.dependencies import DevelopmentIdentity, get_identity
from datahort.api.v1.helpers import require_app
from datahort.database import get_db
from datahort.models import App
from datahort.schemas.apps import AppCreate, AppRead, AppUpdate

router = APIRouter(prefix="/apps", tags=["apps"])
Database = Annotated[Session, Depends(get_db)]
Identity = Annotated[DevelopmentIdentity, Depends(get_identity)]


@router.post("", response_model=AppRead, status_code=status.HTTP_201_CREATED)
def create_app(payload: AppCreate, db: Database, identity: Identity) -> App:
    if payload.slug != identity.app_slug:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="App slug must match X-Datahort-App",
        )
    app = App(owner_id=identity.user_id, **payload.model_dump())
    db.add(app)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="App slug already exists") from error
    db.refresh(app)
    return app


@router.get("", response_model=list[AppRead])
def list_apps(db: Database, identity: Identity) -> list[App]:
    return list(
        db.scalars(
            select(App)
            .where(App.owner_id == identity.user_id, App.slug == identity.app_slug)
            .order_by(App.slug)
        )
    )


@router.get("/{app_id}", response_model=AppRead)
def get_app(app_id: str, db: Database, identity: Identity) -> App:
    return require_app(db, identity, app_id)


@router.patch("/{app_id}", response_model=AppRead)
def update_app(payload: AppUpdate, app_id: str, db: Database, identity: Identity) -> App:
    app = require_app(db, identity, app_id)
    app.name = payload.name
    db.commit()
    db.refresh(app)
    return app


@router.delete("/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_app(app_id: str, db: Database, identity: Identity) -> Response:
    app = require_app(db, identity, app_id)
    db.delete(app)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
