from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from services.security import pkce_challenge

PASSWORD = "correct horse battery staple"
VERIFIER = "v" * 43


def register_and_login(client: TestClient) -> None:
    assert (
        client.post("/auth/register", json={"username": "jonas", "password": PASSWORD}).status_code
        == 201
    )
    login = client.post("/auth/login", json={"username": "jonas", "password": PASSWORD})
    assert login.status_code == 200
    assert client.cookies.get("datahort_session", "").startswith("dhs_")


def authorize(
    client: TestClient,
    access_mode: str = "app_token",
    scopes: list[str] | None = None,
    allowed_origins: str = "https://notetool.xyz",
) -> dict[str, str | list[str] | None]:
    start = client.get(
        "/connect/authorize",
        params={
            "app_name": "Notetool",
            "app_url": "https://notetool.xyz",
            "callback_url": "https://notetool.xyz/datahort/callback",
            "state": "random-state-1234",
            "code_challenge": pkce_challenge(VERIFIER),
            "scopes": "db:read,db:write,files:read,files:write",
        },
        follow_redirects=False,
    )
    assert start.status_code == 303
    approval_path = start.headers["location"]
    page = client.get(approval_path)
    assert page.status_code == 200
    assert "Notetool verbinden" in page.text

    approval = client.post(
        f"{approval_path}/approve",
        data={
            "decision": "approve",
            "access_mode": access_mode,
            "scopes": scopes or ["db:read", "db:write"],
            "allowed_origins": allowed_origins,
        },
        follow_redirects=False,
    )
    assert approval.status_code == 303
    query = parse_qs(urlparse(approval.headers["location"]).query)
    assert query["state"] == ["random-state-1234"]
    exchange = client.post(
        "/api/v1/connect/token",
        json={
            "code": query["code"][0],
            "code_verifier": VERIFIER,
            "callback_url": "https://notetool.xyz/datahort/callback",
        },
    )
    assert exchange.status_code == 200
    result = exchange.json()
    result["_code"] = query["code"][0]
    return result


def test_login_rejects_wrong_password(client: TestClient) -> None:
    register_and_login(client)
    client.post("/auth/logout")

    response = client.post("/auth/login", json={"username": "jonas", "password": "wrong-password"})

    assert response.status_code == 401


def test_app_token_is_one_time_delivered_and_scope_limited(client: TestClient) -> None:
    register_and_login(client)
    result = authorize(client, scopes=["db:read"])
    token = result["credential"]
    app_id = result["app_id"]
    headers = {"Authorization": f"Bearer {token}", "Origin": "https://notetool.xyz"}

    assert client.get(f"/api/v1/apps/{app_id}", headers=headers).status_code == 200
    assert (
        client.post(
            f"/api/v1/apps/{app_id}/collections",
            headers=headers,
            json={"slug": "notes", "type": "notes", "attributes": {}},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/apps/{app_id}", headers={**headers, "Origin": "https://evil.test"}
        ).status_code
        == 403
    )


def test_authorization_code_cannot_be_reused(client: TestClient) -> None:
    register_and_login(client)
    result = authorize(client)
    assert result["credential"].startswith("dhat_")

    replay = client.post(
        "/api/v1/connect/token",
        json={
            "code": result["_code"],
            "code_verifier": VERIFIER,
            "callback_url": "https://notetool.xyz/datahort/callback",
        },
    )
    assert replay.status_code == 400


@pytest.mark.parametrize(("mode", "prefix"), [("app_token", "dhat_"), ("api_key", "dhak_")])
def test_private_access_modes_issue_expected_credentials(
    client: TestClient, mode: str, prefix: str
) -> None:
    register_and_login(client)
    result = authorize(client, access_mode=mode)
    assert result["credential"].startswith(prefix)


def test_public_grant_uses_grant_id_without_a_secret(client: TestClient) -> None:
    register_and_login(client)
    result = authorize(client, access_mode="public", scopes=["db:read"])

    assert result["credential"] is None
    response = client.get(
        f"/api/v1/apps/{result['app_id']}",
        headers={
            "X-Datahort-Grant": result["grant_id"],
            "Origin": "https://notetool.xyz",
        },
    )
    assert response.status_code == 200


def test_owner_can_list_and_revoke_a_grant(client: TestClient) -> None:
    register_and_login(client)
    result = authorize(client)
    token_headers = {"Authorization": f"Bearer {result['credential']}"}

    grants = client.get("/api/v1/grants")
    assert grants.status_code == 200
    assert [grant["id"] for grant in grants.json()] == [result["grant_id"]]
    assert client.delete(f"/api/v1/grants/{result['grant_id']}").status_code == 204
    assert client.get(f"/api/v1/apps/{result['app_id']}", headers=token_headers).status_code == 401


def test_reconnect_reuses_the_existing_app_namespace(client: TestClient) -> None:
    register_and_login(client)
    first = authorize(client)
    first_headers = {"Authorization": f"Bearer {first['credential']}"}
    created = client.post(
        f"/api/v1/apps/{first['app_id']}/collections",
        headers=first_headers,
        json={"slug": "boards", "type": "board", "attributes": {}},
    )
    assert created.status_code == 201

    second = authorize(client)
    second_headers = {"Authorization": f"Bearer {second['credential']}"}

    assert second["app_id"] == first["app_id"]
    assert second["grant_id"] == first["grant_id"]
    assert client.get(f"/api/v1/apps/{first['app_id']}", headers=first_headers).status_code == 401
    grants = client.get("/api/v1/grants")
    assert grants.status_code == 200
    assert [grant["id"] for grant in grants.json()] == [first["grant_id"]]
    collections = client.get(
        f"/api/v1/apps/{second['app_id']}/collections", headers=second_headers
    )
    assert collections.status_code == 200
    assert [collection["slug"] for collection in collections.json()] == ["boards"]
