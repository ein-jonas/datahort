from dataclasses import dataclass
from typing import Annotated

from fastapi import Header, HTTPException, status


@dataclass(frozen=True)
class DevelopmentIdentity:
    user_id: str


def get_identity(
    user_id: Annotated[str | None, Header(alias="X-Datahort-User")] = None,
) -> DevelopmentIdentity:
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="X-Datahort-User header is required",
        )
    return DevelopmentIdentity(user_id=user_id)
