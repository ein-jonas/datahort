from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote, urlparse

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.dependencies import Identity, get_session_identity
from config import Settings, get_settings
from database import get_db
from models.entities import (
    AccessMode,
    App,
    AppGrant,
    AuthorizationCode,
    Collection,
    File,
    GrantCredential,
    GrantOrigin,
    Record,
    RecordPermission,
    User,
    UserSession,
)
from services.security import hash_secret, new_secret

router = APIRouter(prefix="/admin", tags=["admin"], include_in_schema=False)
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")
Database = Annotated[Session, Depends(get_db)]
Configuration = Annotated[Settings, Depends(get_settings)]


def require_admin(request: Request, db: Database, settings: Configuration) -> Identity:
    identity = get_session_identity(request, db, settings)
    if identity is None:
        target = quote(request.url.path, safe="/")
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": f"/auth/login?next_path={target}"},
        )
    if not identity.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return identity


AdminIdentity = Annotated[Identity, Depends(require_admin)]


@router.get("", response_class=HTMLResponse)
def dashboard(
    request: Request, db: Database, settings: Configuration, identity: AdminIdentity
) -> HTMLResponse:
    now = datetime.now(UTC)
    metrics = {
        "users": _count(db, User),
        "active_users": _count(db, User, User.is_active.is_(True)),
        "apps": _count(db, App),
        "active_grants": _count(db, AppGrant, AppGrant.revoked_at.is_(None)),
        "records": _count(db, Record, Record.deleted_at.is_(None)),
        "files": _count(db, File, File.deleted_at.is_(None)),
        "sessions": _count(
            db,
            UserSession,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        ),
        "storage_bytes": db.scalar(
            select(func.coalesce(func.sum(File.size_bytes), 0)).where(File.deleted_at.is_(None))
        ),
    }
    return _render(request, db, settings, identity, "admin/dashboard.html", metrics=metrics)


@router.get("/users", response_class=HTMLResponse)
def users(
    request: Request, db: Database, settings: Configuration, identity: AdminIdentity
) -> HTMLResponse:
    rows = []
    for user in db.scalars(select(User).order_by(User.username)):
        storage_bytes = _user_storage_bytes(db, user.id)
        rows.append(
            {
                "user": user,
                "is_admin": _is_admin(user, settings),
                "apps": _count(db, App, App.owner_id == user.id),
                "storage_display": _format_bytes(storage_bytes),
                "sessions": _count(
                    db,
                    UserSession,
                    UserSession.user_id == user.id,
                    UserSession.revoked_at.is_(None),
                ),
            }
        )
    return _render(request, db, settings, identity, "admin/users.html", rows=rows)


@router.get("/users/{user_id}", response_class=HTMLResponse)
def user_detail(
    user_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
) -> HTMLResponse:
    user = _user_or_404(db, user_id)
    storage_bytes = _user_storage_bytes(db, user.id)
    return _render(
        request,
        db,
        settings,
        identity,
        "admin/user.html",
        selected_user=user,
        selected_user_is_admin=_is_admin(user, settings),
        storage_bytes=storage_bytes,
        storage_display=_format_bytes(storage_bytes),
        file_count=_count(db, File, File.owner_id == user.id),
        apps=list(db.scalars(select(App).where(App.owner_id == user.id).order_by(App.name))),
        sessions=list(
            db.scalars(
                select(UserSession)
                .where(UserSession.user_id == user.id)
                .order_by(UserSession.created_at.desc())
            )
        ),
    )


@router.post("/users/{user_id}/status")
def set_user_status(
    user_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
    csrf_token: Annotated[str, Form()],
    active: Annotated[bool, Form()],
) -> RedirectResponse:
    _verify_csrf(request, db, settings, identity, csrf_token)
    user = _user_or_404(db, user_id)
    if user.id == identity.user_id and not active:
        raise HTTPException(status_code=422, detail="You cannot deactivate your own account")
    user.is_active = active
    if not active:
        _revoke_sessions(db, user.id)
    db.commit()
    return _redirect(f"/admin/users/{user.id}", "Benutzerstatus aktualisiert.")


@router.post("/users/{user_id}/sessions/revoke")
def revoke_user_sessions(
    user_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    _verify_csrf(request, db, settings, identity, csrf_token)
    user = _user_or_404(db, user_id)
    _revoke_sessions(db, user.id)
    db.commit()
    return _redirect(f"/admin/users/{user.id}", "Alle Sitzungen wurden widerrufen.")


@router.post("/users/{user_id}/delete")
def delete_user(
    user_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
    csrf_token: Annotated[str, Form()],
    confirmation: Annotated[str, Form()],
) -> RedirectResponse:
    _verify_csrf(request, db, settings, identity, csrf_token)
    user = _user_or_404(db, user_id)
    if user.id == identity.user_id:
        raise HTTPException(status_code=422, detail="You cannot delete your own account")
    if confirmation.strip().lower() != user.username.lower():
        raise HTTPException(status_code=422, detail="Username confirmation does not match")

    app_ids = select(App.id).where(App.owner_id == user.id)
    storage_names = list(
        db.scalars(
            select(File.storage_name).where(
                or_(File.owner_id == user.id, File.app_id.in_(app_ids))
            )
        )
    )
    collection_ids = select(Collection.id).where(Collection.app_id.in_(app_ids))
    record_ids = select(Record.id).where(
        or_(Record.owner_id == user.id, Record.collection_id.in_(collection_ids))
    )
    grant_ids = select(AppGrant.id).where(
        or_(AppGrant.owner_id == user.id, AppGrant.app_id.in_(app_ids))
    )

    db.execute(delete(GrantCredential).where(GrantCredential.grant_id.in_(grant_ids)))
    db.execute(delete(AuthorizationCode).where(AuthorizationCode.grant_id.in_(grant_ids)))
    db.execute(delete(GrantOrigin).where(GrantOrigin.grant_id.in_(grant_ids)))
    db.execute(
        delete(RecordPermission).where(RecordPermission.record_id.in_(record_ids))
    )
    db.execute(delete(File).where(or_(File.owner_id == user.id, File.app_id.in_(app_ids))))
    db.execute(
        delete(Record).where(
            or_(Record.owner_id == user.id, Record.collection_id.in_(collection_ids))
        )
    )
    db.execute(
        delete(AppGrant).where(
            or_(AppGrant.owner_id == user.id, AppGrant.app_id.in_(app_ids))
        )
    )
    db.execute(delete(Collection).where(Collection.app_id.in_(app_ids)))
    db.execute(delete(App).where(App.owner_id == user.id))
    db.delete(user)
    db.commit()

    for storage_name in storage_names:
        if Path(storage_name).name == storage_name:
            (settings.file_storage_path / storage_name).unlink(missing_ok=True)
    return _redirect("/admin/users", "Benutzer und zugehörige Daten wurden gelöscht.")


@router.get("/apps", response_class=HTMLResponse)
def apps(
    request: Request, db: Database, settings: Configuration, identity: AdminIdentity
) -> HTMLResponse:
    rows = []
    query = select(App, User).outerjoin(User, User.id == App.owner_id).order_by(App.name)
    for app, owner in db.execute(query):
        active_grants = list(
            db.scalars(
                select(AppGrant).where(
                    AppGrant.app_id == app.id, AppGrant.revoked_at.is_(None)
                )
            )
        )
        grant_ids = [grant.id for grant in active_grants]
        origin_rules = (
            list(
                db.scalars(
                    select(GrantOrigin).where(GrantOrigin.grant_id.in_(grant_ids))
                )
            )
            if grant_ids
            else []
        )
        origins = sorted(
            {rule.origin for rule in origin_rules}
        )
        origins_display = ", ".join(origins) or "—"
        storage_bytes = _app_storage_bytes(db, app.id)
        active_scopes = {
            scope
            for scopes in (
                [rule.scopes for rule in origin_rules]
                or [grant.scopes for grant in active_grants]
            )
            for scope in scopes
        }
        collection_count = _count(db, Collection, Collection.app_id == app.id)
        record_count = int(
            db.scalar(
                select(func.count())
                .select_from(Record)
                .join(Collection)
                .where(Collection.app_id == app.id, Record.deleted_at.is_(None))
            )
            or 0
        )
        file_count = _count(db, File, File.app_id == app.id, File.deleted_at.is_(None))
        rows.append(
            {
                "app": app,
                "owner": owner,
                "entries": collection_count + record_count + file_count,
                "storage_display": _format_bytes(storage_bytes),
                "origins_display": origins_display,
                "db_scope": _scope_display(active_scopes, "db"),
                "files_scope": _scope_display(active_scopes, "files"),
            }
        )
    return _render(request, db, settings, identity, "admin/apps.html", rows=rows)


@router.get("/apps/{app_id}", response_class=HTMLResponse)
def app_detail(
    app_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
) -> HTMLResponse:
    app = db.get(App, app_id)
    if app is None:
        raise HTTPException(status_code=404, detail="App not found")
    owner = db.get(User, app.owner_id)
    grants = list(
        db.scalars(
            select(AppGrant)
            .where(AppGrant.app_id == app.id)
            .order_by(AppGrant.created_at.desc())
        )
    )
    active_grant = next((grant for grant in grants if grant.revoked_at is None), None)
    origin_rules = (
        list(
            db.scalars(
                select(GrantOrigin)
                .where(GrantOrigin.grant_id == active_grant.id)
                .order_by(GrantOrigin.origin)
            )
        )
        if active_grant
        else []
    )
    active_storage_bytes = int(
        db.scalar(
            select(func.coalesce(func.sum(File.size_bytes), 0)).where(
                File.app_id == app.id, File.deleted_at.is_(None)
            )
        )
        or 0
    )
    return _render(
        request,
        db,
        settings,
        identity,
        "admin/app.html",
        app=app,
        owner=owner,
        collections=list(
            db.scalars(
                select(Collection)
                .where(Collection.app_id == app.id)
                .order_by(Collection.slug)
            )
        ),
        record_counts=list(
            db.execute(
                select(Record.type, func.count())
                .join(Collection)
                .where(Collection.app_id == app.id, Record.deleted_at.is_(None))
                .group_by(Record.type)
                .order_by(Record.type)
            )
        ),
        grants=grants,
        active_grant=active_grant,
        grant_storage={
            grant.id: (
                _format_bytes(grant.max_storage_bytes)
                if grant.max_storage_bytes is not None
                else "unbegrenzt"
            )
            for grant in grants
        },
        origin_rows=[
            {
                "rule": rule,
                "db_access": _scope_display(set(rule.scopes), "db"),
                "files_access": _scope_display(set(rule.scopes), "files"),
            }
            for rule in origin_rules
        ],
        file_count=_count(db, File, File.app_id == app.id, File.deleted_at.is_(None)),
        storage_display=_format_bytes(active_storage_bytes),
    )


@router.post("/apps/{app_id}/grants/{grant_id}/revoke")
def revoke_grant(
    app_id: str,
    grant_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    _verify_csrf(request, db, settings, identity, csrf_token)
    grant = db.get(AppGrant, grant_id)
    if grant is None or grant.app_id != app_id:
        raise HTTPException(status_code=404, detail="Grant not found")
    now = datetime.now(UTC)
    grant.revoked_at = now
    for credential in db.scalars(
        select(GrantCredential).where(
            GrantCredential.grant_id == grant.id,
            GrantCredential.revoked_at.is_(None),
        )
    ):
        credential.revoked_at = now
    db.commit()
    return _redirect(f"/admin/apps/{app_id}", "Freigabe wurde widerrufen.")


@router.get("/apps/{app_id}/grants/{grant_id}/revoke", response_class=HTMLResponse)
def revoke_grant_page(
    app_id: str,
    grant_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
) -> HTMLResponse:
    app, grant = _app_grant_or_404(db, app_id, grant_id)
    return _render(
        request,
        db,
        settings,
        identity,
        "admin/grant-confirm.html",
        app=app,
        grant=grant,
        action="revoke",
    )


@router.get("/apps/{app_id}/grants/{grant_id}/activate", response_class=HTMLResponse)
def activate_grant_page(
    app_id: str,
    grant_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
) -> HTMLResponse:
    app, grant = _app_grant_or_404(db, app_id, grant_id)
    return _render(
        request,
        db,
        settings,
        identity,
        "admin/grant-confirm.html",
        app=app,
        grant=grant,
        action="activate",
    )


@router.post("/apps/{app_id}/grants/{grant_id}/activate")
def activate_grant(
    app_id: str,
    grant_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    _verify_csrf(request, db, settings, identity, csrf_token)
    _, grant = _app_grant_or_404(db, app_id, grant_id)
    grant.revoked_at = None
    for credential in db.scalars(
        select(GrantCredential).where(GrantCredential.grant_id == grant.id)
    ):
        credential.revoked_at = None
    db.commit()
    return _redirect(f"/admin/apps/{app_id}", "Freigabe wurde aktiviert.")


@router.get("/apps/{app_id}/grants/{grant_id}/delete", response_class=HTMLResponse)
def delete_grant_page(
    app_id: str,
    grant_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
) -> HTMLResponse:
    app, grant = _app_grant_or_404(db, app_id, grant_id)
    return _render(
        request,
        db,
        settings,
        identity,
        "admin/grant-confirm.html",
        app=app,
        grant=grant,
        action="delete",
    )


@router.post("/apps/{app_id}/grants/{grant_id}/delete")
def delete_grant(
    app_id: str,
    grant_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    _verify_csrf(request, db, settings, identity, csrf_token)
    _, grant = _app_grant_or_404(db, app_id, grant_id)
    db.execute(delete(GrantCredential).where(GrantCredential.grant_id == grant.id))
    db.execute(delete(AuthorizationCode).where(AuthorizationCode.grant_id == grant.id))
    db.execute(delete(GrantOrigin).where(GrantOrigin.grant_id == grant.id))
    db.delete(grant)
    db.commit()
    return _redirect(f"/admin/apps/{app_id}", "Freigabe wurde gelöscht.")


@router.get("/apps/{app_id}/grants/{grant_id}/edit", response_class=HTMLResponse)
def edit_grant_page(
    app_id: str,
    grant_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
) -> HTMLResponse:
    app, grant = _app_grant_or_404(db, app_id, grant_id)
    return _render(
        request,
        db,
        settings,
        identity,
        "admin/grant-edit.html",
        app=app,
        grant=grant,
        max_storage_mb=_bytes_as_mb(grant.max_storage_bytes),
    )


@router.post("/apps/{app_id}/grants/{grant_id}/edit")
def edit_grant(
    app_id: str,
    grant_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
    csrf_token: Annotated[str, Form()],
    max_storage_mb: Annotated[str, Form()] = "",
) -> RedirectResponse:
    _verify_csrf(request, db, settings, identity, csrf_token)
    _, grant = _app_grant_or_404(db, app_id, grant_id)
    if max_storage_mb.strip():
        try:
            parsed_mb = Decimal(max_storage_mb)
        except InvalidOperation as error:
            raise HTTPException(status_code=422, detail="Invalid maximum file size") from error
        if not parsed_mb.is_finite() or parsed_mb <= 0:
            raise HTTPException(status_code=422, detail="Maximum file size must be positive")
        grant.max_storage_bytes = int(
            (parsed_mb * 1024 * 1024).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
    else:
        grant.max_storage_bytes = None
    db.commit()
    return _redirect(f"/admin/apps/{app_id}", "Freigabe wurde aktualisiert.")


@router.post("/apps/{app_id}/grants/{grant_id}/origins")
def add_grant_origin(
    app_id: str,
    grant_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
    csrf_token: Annotated[str, Form()],
    origin: Annotated[str, Form()],
    db_access: Annotated[str, Form()],
    files_access: Annotated[str, Form()],
) -> RedirectResponse:
    _verify_csrf(request, db, settings, identity, csrf_token)
    _, grant = _app_grant_or_404(db, app_id, grant_id)
    normalized_origin = _normalize_origin(origin.strip())
    if db.scalar(
        select(GrantOrigin.id).where(
            GrantOrigin.grant_id == grant.id,
            GrantOrigin.origin == normalized_origin,
        )
    ):
        raise HTTPException(status_code=409, detail="Origin already exists")
    db.add(
        GrantOrigin(
            grant_id=grant.id,
            origin=normalized_origin,
            scopes=_scopes_from_access(db_access, files_access),
        )
    )
    db.commit()
    return _redirect(f"/admin/apps/{app_id}", "Origin wurde hinzugefügt.")


@router.get("/apps/{app_id}/grants/{grant_id}/origins/new", response_class=HTMLResponse)
def add_grant_origin_page(
    app_id: str,
    grant_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
) -> HTMLResponse:
    app, grant = _app_grant_or_404(db, app_id, grant_id)
    return _render(
        request,
        db,
        settings,
        identity,
        "admin/origin-new.html",
        app=app,
        grant=grant,
    )


@router.get(
    "/apps/{app_id}/grants/{grant_id}/origins/{origin_id}/edit",
    response_class=HTMLResponse,
)
def edit_grant_origin_page(
    app_id: str,
    grant_id: str,
    origin_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
) -> HTMLResponse:
    app, grant = _app_grant_or_404(db, app_id, grant_id)
    origin_rule = _origin_rule_or_404(db, grant.id, origin_id)
    return _render(
        request,
        db,
        settings,
        identity,
        "admin/origin-edit.html",
        app=app,
        grant=grant,
        origin_rule=origin_rule,
        db_access=_scope_access(origin_rule.scopes, "db"),
        files_access=_scope_access(origin_rule.scopes, "files"),
    )


@router.post("/apps/{app_id}/grants/{grant_id}/origins/{origin_id}/edit")
def edit_grant_origin(
    app_id: str,
    grant_id: str,
    origin_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
    csrf_token: Annotated[str, Form()],
    origin: Annotated[str, Form()],
    db_access: Annotated[str, Form()],
    files_access: Annotated[str, Form()],
) -> RedirectResponse:
    _verify_csrf(request, db, settings, identity, csrf_token)
    _, grant = _app_grant_or_404(db, app_id, grant_id)
    origin_rule = _origin_rule_or_404(db, grant.id, origin_id)
    origin_rule.origin = _normalize_origin(origin.strip())
    origin_rule.scopes = _scopes_from_access(db_access, files_access)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Origin already exists") from error
    return _redirect(f"/admin/apps/{app_id}", "Origin wurde aktualisiert.")


@router.post("/apps/{app_id}/grants/{grant_id}/origins/{origin_id}/delete")
def delete_grant_origin(
    app_id: str,
    grant_id: str,
    origin_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    _verify_csrf(request, db, settings, identity, csrf_token)
    _, grant = _app_grant_or_404(db, app_id, grant_id)
    origin_rule = _origin_rule_or_404(db, grant.id, origin_id)
    db.delete(origin_rule)
    db.commit()
    return _redirect(f"/admin/apps/{app_id}", "Origin wurde entfernt.")


@router.get(
    "/apps/{app_id}/grants/{grant_id}/origins/{origin_id}/delete",
    response_class=HTMLResponse,
)
def delete_grant_origin_page(
    app_id: str,
    grant_id: str,
    origin_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
) -> HTMLResponse:
    app, grant = _app_grant_or_404(db, app_id, grant_id)
    origin_rule = _origin_rule_or_404(db, grant.id, origin_id)
    return _render(
        request,
        db,
        settings,
        identity,
        "admin/origin-confirm.html",
        app=app,
        grant=grant,
        origin_rule=origin_rule,
    )


@router.get("/security", response_class=HTMLResponse)
def security_page(
    request: Request, db: Database, settings: Configuration, identity: AdminIdentity
) -> HTMLResponse:
    now = datetime.now(UTC)
    values = {
        "cookie_secure": settings.cookie_secure,
        "development_identity": settings.allow_development_identity,
        "cors_origins": settings.cors_origins,
        "configured_admins": settings.admin_users,
        "active_sessions": _count(
            db,
            UserSession,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        ),
        "active_credentials": _count(
            db, GrantCredential, GrantCredential.revoked_at.is_(None)
        ),
        "active_public_grants": _count(
            db,
            AppGrant,
            AppGrant.revoked_at.is_(None),
            AppGrant.access_mode == AccessMode.PUBLIC,
        ),
    }
    return _render(request, db, settings, identity, "admin/security.html", values=values)


def _render(
    request: Request,
    db: Session,
    settings: Settings,
    identity: Identity,
    name: str,
    **context: Any,
) -> HTMLResponse:
    csrf_token = request.cookies.get(settings.csrf_cookie_name)
    session = db.get(UserSession, identity.session_id)
    set_cookie = False
    if session is None:
        raise HTTPException(status_code=401, detail="Session not found")
    if not csrf_token or session.csrf_token_hash != hash_secret(csrf_token):
        csrf_token = new_secret("dhcsrf")
        session.csrf_token_hash = hash_secret(csrf_token)
        db.commit()
        set_cookie = True
    response = templates.TemplateResponse(
        request=request,
        name=name,
        context={
            "identity": identity,
            "csrf_token": csrf_token,
            "message": request.query_params.get("message"),
            **context,
        },
    )
    if set_cookie:
        response.set_cookie(
            settings.csrf_cookie_name,
            csrf_token,
            max_age=settings.session_days * 86400,
            httponly=False,
            secure=settings.cookie_secure,
            samesite="strict",
            path="/",
        )
    return response


def _verify_csrf(
    request: Request,
    db: Session,
    settings: Settings,
    identity: Identity,
    submitted: str,
) -> None:
    cookie = request.cookies.get(settings.csrf_cookie_name)
    session = db.get(UserSession, identity.session_id)
    if (
        not cookie
        or not submitted
        or cookie != submitted
        or session is None
        or session.csrf_token_hash != hash_secret(submitted)
    ):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")


def _count(db: Session, model: type[Any], *filters: Any) -> int:
    return int(db.scalar(select(func.count()).select_from(model).where(*filters)) or 0)


def _user_or_404(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _revoke_sessions(db: Session, user_id: str) -> None:
    now = datetime.now(UTC)
    for session in db.scalars(
        select(UserSession).where(
            UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
        )
    ):
        session.revoked_at = now


def _redirect(path: str, message: str) -> RedirectResponse:
    return RedirectResponse(f"{path}?message={quote(message)}", status_code=303)


def _is_admin(user: User, settings: Settings) -> bool:
    return user.is_admin or user.username.lower() in {
        value.lower() for value in settings.admin_users
    }


def _format_bytes(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def _user_storage_bytes(db: Session, user_id: str) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(File.size_bytes), 0)).where(
                File.owner_id == user_id
            )
        )
        or 0
    )


def _app_storage_bytes(db: Session, app_id: str) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(File.size_bytes), 0)).where(File.app_id == app_id)
        )
        or 0
    )


def _scope_display(scopes: set[str], resource: str) -> str:
    can_read = f"{resource}:read" in scopes
    can_write = f"{resource}:write" in scopes
    if can_read and can_write:
        return "read/write"
    if can_read:
        return "read"
    if can_write:
        return "write"
    return "none"


def _scope_access(scopes: list[str], resource: str) -> str:
    return _scope_display(set(scopes), resource).replace("/", "_")


def _scopes_from_access(db_access: str, files_access: str) -> list[str]:
    scopes: list[str] = []
    for resource, access in (("db", db_access), ("files", files_access)):
        if access not in {"none", "read", "write", "read_write"}:
            raise HTTPException(status_code=422, detail=f"Invalid {resource} access")
        if access in {"read", "read_write"}:
            scopes.append(f"{resource}:read")
        if access in {"write", "read_write"}:
            scopes.append(f"{resource}:write")
    return scopes


def _normalize_origin(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(status_code=422, detail=f"Invalid origin: {value}")
    if parsed.path not in {"", "/"} or parsed.params or parsed.query or parsed.fragment:
        raise HTTPException(status_code=422, detail=f"Origin must not contain a path: {value}")
    return f"{parsed.scheme}://{parsed.netloc}"


def _app_grant_or_404(db: Session, app_id: str, grant_id: str) -> tuple[App, AppGrant]:
    app = db.get(App, app_id)
    grant = db.get(AppGrant, grant_id)
    if app is None or grant is None or grant.app_id != app.id:
        raise HTTPException(status_code=404, detail="Grant not found")
    return app, grant


def _origin_rule_or_404(db: Session, grant_id: str, origin_id: str) -> GrantOrigin:
    origin_rule = db.scalar(
        select(GrantOrigin).where(
            GrantOrigin.id == origin_id,
            GrantOrigin.grant_id == grant_id,
        )
    )
    if origin_rule is None:
        raise HTTPException(status_code=404, detail="Origin rule not found")
    return origin_rule


def _bytes_as_mb(size: int | None) -> str:
    if size is None:
        return ""
    value = size / (1024 * 1024)
    return f"{value:.6f}".rstrip("0").rstrip(".")
