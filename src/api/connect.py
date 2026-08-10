import html
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Annotated
from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from api.dependencies import Identity, get_session_identity
from config import Settings, get_settings
from database import get_db
from models.entities import (
    AccessMode,
    App,
    AppGrant,
    AuthorizationCode,
    ConnectRequest,
    CredentialType,
    GrantCredential,
    GrantOrigin,
)
from schemas.auth import TokenExchange, TokenResponse
from schemas.common import validate_slug
from services.security import hash_secret, new_secret, pkce_challenge

router = APIRouter(tags=["connect"])
Database = Annotated[Session, Depends(get_db)]
Configuration = Annotated[Settings, Depends(get_settings)]
VALID_SCOPES = {"db:read", "db:write", "files:read", "files:write"}


@router.get("/connect/authorize", operation_id="start_connect")
def start_connect(
    db: Database,
    app_name: Annotated[str, Query(min_length=1, max_length=255)],
    app_url: Annotated[str, Query(max_length=2048)],
    callback_url: Annotated[str, Query(max_length=2048)],
    state_value: Annotated[str, Query(alias="state", min_length=16, max_length=255)],
    code_challenge: Annotated[
        str, Query(min_length=43, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    ],
    scopes: Annotated[str, Query()] = "db:read,db:write",
) -> RedirectResponse:
    app_origin = _origin(app_url)
    callback_origin = _origin(callback_url)
    if urlparse(callback_url).fragment:
        raise HTTPException(status_code=422, detail="Callback URL must not contain a fragment")
    if app_origin != callback_origin:
        raise HTTPException(status_code=422, detail="Callback must use the app origin")
    requested = _scopes(scopes.split(","))
    connect_request = ConnectRequest(
        app_name=app_name,
        app_url=app_url,
        callback_url=callback_url,
        state=state_value,
        code_challenge=code_challenge,
        requested_scopes=requested,
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )
    db.add(connect_request)
    db.commit()
    db.refresh(connect_request)
    return RedirectResponse(f"/connect/{connect_request.id}", status_code=303)


@router.get("/connect/{request_id}", response_class=HTMLResponse, include_in_schema=False)
def approve_page(
    request_id: str, request: Request, db: Database, settings: Configuration
) -> HTMLResponse:
    connect_request = _active_request(db, request_id)
    identity = _optional_session_identity(request, db, settings)
    if identity is None:
        return RedirectResponse(f"/auth/login?next_path=/connect/{request_id}", status_code=303)
    checkboxes = "".join(
        f'<label><input type="checkbox" name="scopes" value="{html.escape(scope)}" checked> '
        f"{html.escape(scope)}</label><br>"
        for scope in connect_request.requested_scopes
    )
    origin = _origin(connect_request.app_url)
    content = f"""<!doctype html><html><head><meta charset=utf-8><title>App verbinden</title></head>
<body><main><h1>{html.escape(connect_request.app_name)} verbinden</h1>
<p>App: <a href="{html.escape(connect_request.app_url)}">
{html.escape(connect_request.app_url)}</a></p>
<form method=post action="/connect/{request_id}/approve">{checkboxes}
<label>Zugangsart <select name=access_mode><option value=app_token>App-Token</option>
<option value=api_key>API-Key</option><option value=public>Öffentlich</option></select></label><br>
<p>Browser-Origin: {html.escape(origin)}</p>
<label>Maximaler Speicher für diesen Datenbereich in MB
<input type=number min=0.1 step=0.1 name=max_storage_mb></label><br>
<button name=decision value=approve>Freigeben</button>
<button name=decision value=deny>Ablehnen</button>
</form></main></body></html>"""
    return HTMLResponse(content, headers={"Referrer-Policy": "no-referrer"})


@router.post("/connect/{request_id}/approve", include_in_schema=False)
def approve(
    request_id: str,
    request: Request,
    db: Database,
    settings: Configuration,
    access_mode: Annotated[AccessMode, Form()],
    decision: Annotated[str, Form()],
    scopes: Annotated[list[str] | None, Form()] = None,
    max_storage_mb: Annotated[str, Form()] = "",
) -> RedirectResponse:
    connect_request = _active_request(db, request_id)
    identity = _optional_session_identity(request, db, settings)
    if identity is None:
        return RedirectResponse(f"/auth/login?next_path=/connect/{request_id}", status_code=303)
    if decision != "approve":
        return _callback(
            connect_request, {"error": "access_denied", "state": connect_request.state}
        )

    approved_scopes = _scopes(scopes or [])
    if not set(approved_scopes).issubset(connect_request.requested_scopes):
        raise HTTPException(status_code=422, detail="Unrequested scope")
    app_origin = _origin(connect_request.app_url)
    app = _find_existing_app(db, identity.user_id, connect_request.app_url)
    if app is None:
        app = App(
            owner_id=identity.user_id,
            slug=_next_app_slug(db, identity.user_id, connect_request.app_url),
            name=connect_request.app_name,
            source_url=connect_request.app_url,
        )
        db.add(app)
        db.flush()
    grant = db.scalar(
        select(AppGrant).where(
            AppGrant.owner_id == identity.user_id,
            AppGrant.app_id == app.id,
        )
    )
    now = datetime.now(UTC)
    if grant is None:
        grant = AppGrant(owner_id=identity.user_id, app_id=app.id)
        db.add(grant)
    else:
        for credential in db.scalars(
            select(GrantCredential).where(
                GrantCredential.grant_id == grant.id,
                GrantCredential.revoked_at.is_(None),
            )
        ):
            credential.revoked_at = now
        db.execute(delete(AuthorizationCode).where(AuthorizationCode.grant_id == grant.id))
    grant.app_name = connect_request.app_name
    grant.app_url = connect_request.app_url
    grant.callback_url = connect_request.callback_url
    grant.access_mode = access_mode
    grant.scopes = approved_scopes
    grant.max_storage_bytes = _megabytes_as_bytes(max_storage_mb)
    grant.revoked_at = None
    db.flush()
    origin_rule = db.scalar(
        select(GrantOrigin).where(
            GrantOrigin.grant_id == grant.id,
            GrantOrigin.origin == app_origin,
        )
    )
    if origin_rule is None:
        db.add(
            GrantOrigin(grant_id=grant.id, origin=app_origin, scopes=approved_scopes)
        )
    else:
        origin_rule.scopes = approved_scopes
    raw_code = new_secret("dhc")
    db.add(
        AuthorizationCode(
            grant_id=grant.id,
            code_hash=hash_secret(raw_code),
            code_challenge=connect_request.code_challenge,
            callback_url=connect_request.callback_url,
            expires_at=datetime.now(UTC) + timedelta(minutes=2),
        )
    )
    connect_request.consumed_at = now
    db.commit()
    return _callback(
        connect_request,
        {"code": raw_code, "state": connect_request.state, "grant_id": grant.id},
    )


@router.post("/api/v1/connect/token", response_model=TokenResponse, operation_id="exchange_code")
def exchange_code(payload: TokenExchange, db: Database) -> TokenResponse:
    authorization_code = db.scalar(
        select(AuthorizationCode).where(AuthorizationCode.code_hash == hash_secret(payload.code))
    )
    if (
        authorization_code is None
        or authorization_code.consumed_at is not None
        or _expired(authorization_code.expires_at)
        or authorization_code.callback_url != payload.callback_url
        or not _constant_equal(
            authorization_code.code_challenge, pkce_challenge(payload.code_verifier)
        )
    ):
        raise HTTPException(status_code=400, detail="Invalid authorization code")
    grant = db.get(AppGrant, authorization_code.grant_id)
    if grant is None or grant.revoked_at is not None:
        raise HTTPException(status_code=400, detail="Grant is not active")

    raw_credential: str | None = None
    token_type: str | None = None
    if grant.access_mode != AccessMode.PUBLIC:
        credential_type = (
            CredentialType.APP_TOKEN
            if grant.access_mode == AccessMode.APP_TOKEN
            else CredentialType.API_KEY
        )
        raw_credential = new_secret(
            "dhat" if credential_type == CredentialType.APP_TOKEN else "dhak"
        )
        db.add(
            GrantCredential(
                grant_id=grant.id,
                credential_type=credential_type,
                token_hash=hash_secret(raw_credential),
            )
        )
        token_type = "Bearer"
    authorization_code.consumed_at = datetime.now(UTC)
    db.commit()
    return TokenResponse(
        access_mode=grant.access_mode.value,
        credential=raw_credential,
        token_type=token_type,
        app_id=grant.app_id,
        grant_id=grant.id,
        scopes=grant.scopes,
    )


def _active_request(db: Session, request_id: str) -> ConnectRequest:
    connect_request = db.get(ConnectRequest, request_id)
    if (
        connect_request is None
        or connect_request.consumed_at is not None
        or _expired(connect_request.expires_at)
    ):
        raise HTTPException(status_code=404, detail="Connect request not found or expired")
    return connect_request


def _optional_session_identity(
    request: Request, db: Session, settings: Settings
) -> Identity | None:
    return get_session_identity(request, db, settings)


def _origin(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username:
        raise HTTPException(status_code=422, detail="URL must be an absolute HTTP(S) URL")
    if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1"}:
        raise HTTPException(status_code=422, detail="HTTPS is required outside localhost")
    port_number = parsed.port
    if (parsed.scheme, port_number) in {("https", 443), ("http", 80)}:
        port_number = None
    port = f":{port_number}" if port_number else ""
    return f"{parsed.scheme}://{parsed.hostname}{port}"


def _scopes(values: list[str]) -> list[str]:
    result = sorted({value.strip() for value in values if value.strip()})
    unknown = set(result) - VALID_SCOPES
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown scopes: {', '.join(sorted(unknown))}")
    return result


def _megabytes_as_bytes(value: str) -> int | None:
    if not value.strip():
        return None
    try:
        parsed = Decimal(value)
    except InvalidOperation as error:
        raise HTTPException(status_code=422, detail="Invalid maximum storage") from error
    if not parsed.is_finite() or parsed <= 0:
        raise HTTPException(status_code=422, detail="Maximum storage must be positive")
    return int((parsed * 1024 * 1024).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _next_app_slug(db: Session, owner_id: str, app_url: str) -> str:
    host = urlparse(app_url).hostname or "app"
    base = "-".join(part for part in host.lower().replace(".", "-").split("-") if part)
    base = validate_slug(base[:90] or "app")
    suffix = 1
    while db.scalar(
        select(App.id).where(App.owner_id == owner_id, App.slug == f"{base}-{suffix}")
    ):
        suffix += 1
    return f"{base}-{suffix}"


def _find_existing_app(db: Session, owner_id: str, app_url: str) -> App | None:
    app = db.scalar(
        select(App).where(App.owner_id == owner_id, App.source_url == app_url).limit(1)
    )
    if app is not None:
        return app
    app = db.scalar(
        select(App)
        .join(AppGrant, AppGrant.app_id == App.id)
        .where(AppGrant.owner_id == owner_id, AppGrant.app_url == app_url)
        .order_by(AppGrant.created_at, AppGrant.id)
        .limit(1)
    )
    if app is not None:
        app.source_url = app_url
    return app


def _callback(connect_request: ConnectRequest, parameters: dict[str, str]) -> RedirectResponse:
    separator = "&" if "?" in connect_request.callback_url else "?"
    return RedirectResponse(
        connect_request.callback_url + separator + urlencode(parameters), status_code=303
    )


def _expired(value: datetime) -> bool:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value <= datetime.now(UTC)


def _constant_equal(left: str, right: str) -> bool:
    import hmac

    return hmac.compare_digest(left, right)
