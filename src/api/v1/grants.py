from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.dependencies import Identity, get_identity
from database import get_db
from models.entities import AppGrant, GrantCredential
from schemas.grants import GrantRead

router = APIRouter(prefix="/grants", tags=["grants"])
Database = Annotated[Session, Depends(get_db)]
CurrentIdentity = Annotated[Identity, Depends(get_identity)]


@router.get("", response_model=list[GrantRead], operation_id="list_grants")
def list_grants(db: Database, identity: CurrentIdentity) -> list[AppGrant]:
    _require_owner(identity)
    return list(
        db.scalars(
            select(AppGrant)
            .where(AppGrant.owner_id == identity.user_id)
            .order_by(AppGrant.created_at.desc())
        )
    )


@router.delete(
    "/{grant_id}", status_code=status.HTTP_204_NO_CONTENT, operation_id="revoke_grant"
)
def revoke_grant(grant_id: str, db: Database, identity: CurrentIdentity) -> Response:
    _require_owner(identity)
    grant = db.scalar(
        select(AppGrant).where(
            AppGrant.id == grant_id,
            AppGrant.owner_id == identity.user_id,
            AppGrant.revoked_at.is_(None),
        )
    )
    if grant is None:
        raise HTTPException(status_code=404, detail="Grant not found")
    now = datetime.now(UTC)
    grant.revoked_at = now
    credentials = db.scalars(
        select(GrantCredential).where(
            GrantCredential.grant_id == grant.id,
            GrantCredential.revoked_at.is_(None),
        )
    )
    for credential in credentials:
        credential.revoked_at = now
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _require_owner(identity: Identity) -> None:
    if not identity.is_owner:
        raise HTTPException(status_code=403, detail="Owner session required")
