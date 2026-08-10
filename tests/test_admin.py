from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from services.security import pkce_challenge

PASSWORD = "correct horse battery staple"
VERIFIER = "a" * 43


def register(client: TestClient, username: str) -> str:
    response = client.post(
        "/auth/register", json={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 201
    return response.json()["id"]


def login(client: TestClient, username: str) -> None:
    response = client.post("/auth/login", json={"username": username, "password": PASSWORD})
    assert response.status_code == 200


def create_grant(client: TestClient) -> dict[str, str]:
    start = client.get(
        "/connect/authorize",
        params={
            "app_name": "Notebook",
            "app_url": "https://notetool.xyz/",
            "callback_url": "https://notetool.xyz/datahort/callback",
            "state": "admin-test-state-1",
            "code_challenge": pkce_challenge(VERIFIER),
            "scopes": "db:read,db:write",
        },
        follow_redirects=False,
    )
    approval = client.post(
        f"{start.headers['location']}/approve",
        data={
            "decision": "approve",
            "access_mode": "app_token",
            "scopes": ["db:read", "db:write"],
            "allowed_origins": "https://notetool.xyz",
        },
        follow_redirects=False,
    )
    query = parse_qs(urlparse(approval.headers["location"]).query)
    exchange = client.post(
        "/api/v1/connect/token",
        json={
            "code": query["code"][0],
            "code_verifier": VERIFIER,
            "callback_url": "https://notetool.xyz/datahort/callback",
        },
    )
    assert exchange.status_code == 200
    return exchange.json()


def test_admin_requires_login_and_admin_role(client: TestClient) -> None:
    anonymous = client.get("/admin", follow_redirects=False)
    assert anonymous.status_code == 303
    assert anonymous.headers["location"] == "/auth/login?next_path=/admin"

    register(client, "member")
    login(client, "member")

    assert client.get("/admin").status_code == 403


def test_dashboard_renders_pico_overview(client: TestClient) -> None:
    register(client, "admin")
    login(client, "admin")

    response = client.get("/admin")

    assert response.status_code == 200
    assert "Datahort Admin" in response.text
    assert "https://cdn.jsdelivr.net/npm/@picocss/pico@2/css/pico.min.css" in response.text
    assert "Benutzer" in response.text
    assert "Sicherheit" in response.text


def test_admin_can_block_user_and_revoke_sessions(client: TestClient) -> None:
    register(client, "admin")
    member_id = register(client, "member")
    login(client, "admin")
    page = client.get(f"/admin/users/{member_id}")
    csrf_token = client.cookies["datahort_csrf"]
    assert csrf_token in page.text

    invalid = client.post(
        f"/admin/users/{member_id}/status",
        data={"csrf_token": "wrong", "active": "false"},
    )
    assert invalid.status_code == 403

    blocked = client.post(
        f"/admin/users/{member_id}/status",
        data={"csrf_token": csrf_token, "active": "false"},
        follow_redirects=False,
    )
    assert blocked.status_code == 303
    assert "Benutzerstatus%20aktualisiert" in blocked.headers["location"]
    assert "Gesperrt" in client.get(f"/admin/users/{member_id}").text


def test_admin_manages_grants_on_app_detail(client: TestClient) -> None:
    register(client, "admin")
    login(client, "admin")
    grant = create_grant(client)

    apps = client.get("/admin/apps")
    assert "Notebook" in apps.text
    assert ">Freigaben</a>" not in apps.text

    app_id = grant["app_id"]
    app = client.get(f"/admin/apps/{app_id}")
    assert "Freigaben und Berechtigungen" in app.text
    assert "db:read, db:write" in app.text
    assert "https://notetool.xyz" in app.text

    csrf_token = client.cookies["datahort_csrf"]
    wrong_app = client.post(
        f"/admin/apps/not-the-app/grants/{grant['grant_id']}/revoke",
        data={"csrf_token": csrf_token},
    )
    assert wrong_app.status_code == 404

    revoked = client.post(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/revoke",
        data={"csrf_token": csrf_token},
        follow_redirects=False,
    )
    assert revoked.status_code == 303
    assert f"/admin/apps/{app_id}" in revoked.headers["location"]
    assert "Widerrufen" in client.get(f"/admin/apps/{app_id}").text
