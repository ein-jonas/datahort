from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import Settings, get_settings
from database import get_db
from models.entities import AppGrant, GrantCredential, GrantOrigin, User, UserSession
from services.security import hash_secret


@dataclass(frozen=True)
class Identity:
    user_id: str
    source: str
    username: str | None = None
    session_id: str | None = None
    is_admin: bool = False
    app_id: str | None = None
    grant_id: str | None = None
    scopes: frozenset[str] = frozenset()
    max_storage_bytes: int | None = None

    @property
    def is_owner(self) -> bool:
        return self.source in {"session", "development"}

    def require_scope(self, scope: str) -> None:
        if not self.is_owner and scope not in self.scopes:
            raise HTTPException(status_code=403, detail=f"Missing scope: {scope}")


Database = Annotated[Session, Depends(get_db)]
Configuration = Annotated[Settings, Depends(get_settings)]


def get_identity(
    request: Request,
    db: Database,
    settings: Configuration,
    authorization: Annotated[str | None, Header()] = None,
    user_id: Annotated[str | None, Header(alias="X-Datahort-User")] = None,
    public_grant: Annotated[str | None, Header(alias="X-Datahort-Grant")] = None,
) -> Identity:
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(status_code=401, detail="Invalid Authorization header")
        credential = db.scalar(
            select(GrantCredential).where(
                GrantCredential.token_hash == hash_secret(token),
                GrantCredential.revoked_at.is_(None),
            )
        )
        if credential is None or _expired(credential.expires_at):
            raise HTTPException(status_code=401, detail="Invalid or expired credential")
        grant = db.get(AppGrant, credential.grant_id)
        if grant is None or grant.revoked_at is not None:
            raise HTTPException(status_code=401, detail="Grant is no longer active")
        return _grant_identity(request, db, grant, "credential")

    session_identity = get_session_identity(request, db, settings)
    if session_identity is not None:
        return session_identity

    if public_grant:
        grant = db.get(AppGrant, public_grant)
        if grant is None or grant.access_mode.value != "public" or grant.revoked_at is not None:
            raise HTTPException(status_code=401, detail="Public grant is not active")
        return _grant_identity(request, db, grant, "public")

    if user_id and settings.allow_development_identity:
        return Identity(user_id=user_id, source="development")

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")


def get_session_identity(request: Request, db: Session, settings: Settings) -> Identity | None:
    session_token = request.cookies.get(settings.session_cookie_name)
    if not session_token:
        return None
    session = db.scalar(
        select(UserSession).where(
            UserSession.token_hash == hash_secret(session_token),
            UserSession.revoked_at.is_(None),
        )
    )
    if session is None or _expired(session.expires_at):
        return None
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    configured_admins = {username.lower() for username in settings.admin_users}
    return Identity(
        user_id=user.id,
        source="session",
        username=user.username,
        session_id=session.id,
        is_admin=user.is_admin or user.username.lower() in configured_admins,
    )


def _grant_identity(request: Request, db: Session, grant: AppGrant, source: str) -> Identity:
    origin = request.headers.get("origin")
    scopes = grant.scopes
    if origin:
        rule = db.scalar(
            select(GrantOrigin).where(
                GrantOrigin.grant_id == grant.id,
                GrantOrigin.origin == origin,
            )
        )
        if rule is None:
            raise HTTPException(status_code=403, detail="Origin is not allowed for this grant")
        scopes = rule.scopes
    return Identity(
        user_id=grant.owner_id,
        source=source,
        app_id=grant.app_id,
        grant_id=grant.id,
        scopes=frozenset(scopes),
        max_storage_bytes=grant.max_storage_bytes,
    )


def _expired(value: datetime | None) -> bool:
    if value is None:
        return False
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value <= datetime.now(UTC)


# Compatibility alias for the existing route annotations.
DevelopmentIdentity = Identity
