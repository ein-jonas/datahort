import html
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config import Settings, get_settings
from database import get_db
from models.entities import User, UserSession
from schemas.auth import Credentials, UserRead
from services.security import hash_password, hash_secret, new_secret, verify_password

router = APIRouter(prefix="/auth", tags=["authentication"])
Database = Annotated[Session, Depends(get_db)]
Configuration = Annotated[Settings, Depends(get_settings)]


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    operation_id="register_user",
)
def register(payload: Credentials, db: Database, settings: Configuration) -> UserRead:
    username = payload.username.strip().lower()
    user = User(
        username=username,
        password_hash=hash_password(payload.password),
        is_admin=username in {value.lower() for value in settings.admin_users},
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username already exists") from error
    db.refresh(user)
    return UserRead(id=user.id, username=user.username)


@router.post("/login", response_model=UserRead, operation_id="login_user")
def login(
    payload: Credentials, response: Response, db: Database, settings: Configuration
) -> UserRead:
    user = _authenticate(db, payload.username, payload.password)
    _start_session(response, db, settings, user)
    return UserRead(id=user.id, username=user.username)


@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page(next_path: str = "/docs") -> str:
    safe_next = (
        next_path if next_path.startswith("/") and not next_path.startswith("//") else "/docs"
    )
    return f"""<!doctype html><html><head><meta charset=utf-8><title>Datahort Login</title></head>
<body><main><h1>Bei Datahort anmelden</h1><form method=post action=/auth/login-form>
<input type=hidden name=next_path value=\"{html.escape(safe_next)}\">
<label>Benutzername <input name=username required></label>
<label>Passwort <input type=password name=password required></label><button>Anmelden</button>
</form><p><a href="/auth/register-page?next_path={html.escape(safe_next)}">Konto anlegen</a></p>
</main></body></html>"""


@router.get("/register-page", response_class=HTMLResponse, include_in_schema=False)
def register_page(next_path: str = "/docs") -> str:
    safe_next = (
        next_path if next_path.startswith("/") and not next_path.startswith("//") else "/docs"
    )
    return f"""<!doctype html><html><head><meta charset=utf-8><title>Datahort Konto</title></head>
<body><main><h1>Datahort-Konto anlegen</h1><form method=post action=/auth/register-form>
<input type=hidden name=next_path value=\"{html.escape(safe_next)}\">
<label>Benutzername <input name=username required></label>
<label>Passwort (mindestens 12 Zeichen)
<input type=password name=password minlength=12 required></label>
<button>Konto anlegen</button></form></main></body></html>"""


@router.post("/register-form", include_in_schema=False)
def register_form(
    db: Database,
    settings: Configuration,
    username: Annotated[str, Form()],
    password: Annotated[str, Form(min_length=12, max_length=1024)],
    next_path: Annotated[str, Form()] = "/docs",
) -> RedirectResponse:
    normalized_username = username.strip().lower()
    user = User(
        username=normalized_username,
        password_hash=hash_password(password),
        is_admin=normalized_username in {value.lower() for value in settings.admin_users},
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username already exists") from error
    db.refresh(user)
    target = next_path if next_path.startswith("/") and not next_path.startswith("//") else "/docs"
    redirect = RedirectResponse(target, status_code=303)
    _start_session(redirect, db, settings, user)
    return redirect


@router.post("/login-form", include_in_schema=False)
def login_form(
    response: Response,
    db: Database,
    settings: Configuration,
    username: Annotated[str, Form()],
    password: Annotated[str, Form()],
    next_path: Annotated[str, Form()] = "/docs",
) -> RedirectResponse:
    user = _authenticate(db, username, password)
    target = next_path if next_path.startswith("/") and not next_path.startswith("//") else "/docs"
    redirect = RedirectResponse(target, status_code=303)
    _start_session(redirect, db, settings, user)
    return redirect


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, operation_id="logout_user")
def logout(
    request: Request,
    response: Response,
    db: Database,
    settings: Configuration,
) -> None:
    session_token = request.cookies.get(settings.session_cookie_name)
    if session_token:
        session = db.scalar(
            select(UserSession).where(UserSession.token_hash == hash_secret(session_token))
        )
        if session is not None:
            session.revoked_at = datetime.now(UTC)
            db.commit()
    response.delete_cookie(settings.session_cookie_name)
    response.delete_cookie(settings.csrf_cookie_name)


def _authenticate(db: Session, username: str, password: str) -> User:
    user = db.scalar(select(User).where(User.username == username.strip().lower()))
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return user


def _start_session(response: Response, db: Session, settings: Settings, user: User) -> None:
    token = new_secret("dhs")
    csrf_token = new_secret("dhcsrf")
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_secret(token),
            csrf_token_hash=hash_secret(csrf_token),
            expires_at=datetime.now(UTC) + timedelta(days=settings.session_days),
        )
    )
    db.commit()
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        settings.csrf_cookie_name,
        csrf_token,
        max_age=settings.session_days * 86400,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )
