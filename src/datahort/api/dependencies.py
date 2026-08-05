from dataclasses import dataclass
from typing import Annotated

from fastapi import Header, HTTPException, status


@dataclass(frozen=True)
class DevelopmentIdentity:
    user_id: str
    app_slug: str


def get_identity(
    user_id: Annotated[str | None, Header(alias="X-Datahort-User")] = None,
    app_slug: Annotated[str | None, Header(alias="X-Datahort-App")] = None,
) -> DevelopmentIdentity:
    if not user_id or not app_slug:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="X-Datahort-User and X-Datahort-App headers are required",
        )
    return DevelopmentIdentity(user_id=user_id, app_slug=app_slug)
