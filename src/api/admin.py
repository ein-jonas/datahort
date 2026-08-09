from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.dependencies import Identity, get_session_identity
from config import Settings, get_settings
from database import get_db
from models.entities import (
    AccessMode,
    App,
    AppGrant,
    Collection,
    File,
    GrantCredential,
    Record,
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
        rows.append(
            {
                "user": user,
                "is_admin": user.is_admin
                or user.username.lower() in {value.lower() for value in settings.admin_users},
                "apps": _count(db, App, App.owner_id == user.id),
                "grants": _count(db, AppGrant, AppGrant.owner_id == user.id),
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
    return _render(
        request,
        db,
        settings,
        identity,
        "admin/user.html",
        selected_user=user,
        apps=list(db.scalars(select(App).where(App.owner_id == user.id).order_by(App.name))),
        grants=list(
            db.scalars(
                select(AppGrant)
                .where(AppGrant.owner_id == user.id)
                .order_by(AppGrant.created_at.desc())
            )
        ),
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


@router.get("/apps", response_class=HTMLResponse)
def apps(
    request: Request, db: Database, settings: Configuration, identity: AdminIdentity
) -> HTMLResponse:
    rows = []
    query = select(App, User).outerjoin(User, User.id == App.owner_id).order_by(App.name)
    for app, owner in db.execute(query):
        rows.append(
            {
                "app": app,
                "owner": owner,
                "collections": _count(db, Collection, Collection.app_id == app.id),
                "records": db.scalar(
                    select(func.count())
                    .select_from(Record)
                    .join(Collection)
                    .where(Collection.app_id == app.id, Record.deleted_at.is_(None))
                ),
                "files": _count(db, File, File.app_id == app.id, File.deleted_at.is_(None)),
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
        grants=list(
            db.scalars(
                select(AppGrant)
                .where(AppGrant.app_id == app.id)
                .order_by(AppGrant.created_at.desc())
            )
        ),
        file_count=_count(db, File, File.app_id == app.id, File.deleted_at.is_(None)),
        storage_bytes=db.scalar(
            select(func.coalesce(func.sum(File.size_bytes), 0)).where(
                File.app_id == app.id, File.deleted_at.is_(None)
            )
        ),
    )


@router.get("/grants", response_class=HTMLResponse)
def grants(
    request: Request, db: Database, settings: Configuration, identity: AdminIdentity
) -> HTMLResponse:
    rows = list(
        db.execute(
            select(AppGrant, User, App)
            .join(User, User.id == AppGrant.owner_id)
            .join(App, App.id == AppGrant.app_id)
            .order_by(AppGrant.created_at.desc())
        )
    )
    return _render(request, db, settings, identity, "admin/grants.html", rows=rows)


@router.post("/grants/{grant_id}/revoke")
def revoke_grant(
    grant_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    identity: AdminIdentity,
    csrf_token: Annotated[str, Form()],
) -> RedirectResponse:
    _verify_csrf(request, db, settings, identity, csrf_token)
    grant = db.get(AppGrant, grant_id)
    if grant is None:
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
    return _redirect("/admin/grants", "Freigabe wurde widerrufen.")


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
