from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.dependencies import DevelopmentIdentity
from models.entities import App, Collection, Record


def require_app(db: Session, identity: DevelopmentIdentity, app_id: str) -> App:
    if identity.app_id is not None and identity.app_id != app_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="App not found")
    app = db.scalar(
        select(App).where(
            App.id == app_id,
            App.owner_id == identity.user_id,
        )
    )
    if app is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="App not found")
    return app


def require_collection(
    db: Session, identity: DevelopmentIdentity, app_id: str, collection_slug: str
) -> Collection:
    require_app(db, identity, app_id)
    collection = db.scalar(
        select(Collection).where(
            Collection.app_id == app_id,
            Collection.slug == collection_slug,
        )
    )
    if collection is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection not found")
    return collection


def require_record(db: Session, identity: DevelopmentIdentity, record_id: str) -> Record:
    record = db.scalar(
        select(Record)
        .join(Collection)
        .where(
            Record.id == record_id,
            Record.owner_id == identity.user_id,
            Record.deleted_at.is_(None),
        )
    )
    if record is None or (
        identity.app_id is not None and record.collection.app_id != identity.app_id
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")
    return record
