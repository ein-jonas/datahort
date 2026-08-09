from pydantic import BaseModel, Field


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=12, max_length=1024)


class UserRead(BaseModel):
    id: str
    username: str


class TokenExchange(BaseModel):
    code: str = Field(min_length=20)
    code_verifier: str = Field(
        min_length=43, max_length=128, pattern=r"^[A-Za-z0-9._~-]+$"
    )
    callback_url: str = Field(min_length=1, max_length=2048)


class TokenResponse(BaseModel):
    access_mode: str
    credential: str | None
    token_type: str | None
    app_id: str
    grant_id: str
    scopes: list[str]
