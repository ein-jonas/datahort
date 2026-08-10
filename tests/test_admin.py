import re
from pathlib import Path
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


def test_admin_sees_storage_and_deletes_user_data(
    client: TestClient, tmp_path: Path
) -> None:
    register(client, "admin")
    member_id = register(client, "member")
    member_headers = {"X-Datahort-User": member_id}
    app_response = client.post(
        "/api/v1/apps",
        headers=member_headers,
        json={"slug": "member-app", "name": "Member App"},
    )
    assert app_response.status_code == 201
    app_id = app_response.json()["id"]
    upload = client.post(
        f"/api/v1/apps/{app_id}/files",
        headers=member_headers,
        files={"upload": ("note.txt", b"hello storage", "text/plain")},
    )
    assert upload.status_code == 201
    stored_files = list((tmp_path / "files").iterdir())
    assert len(stored_files) == 1
    stored_file = stored_files[0]
    assert stored_file.is_file()

    login(client, "admin")
    detail = client.get(f"/admin/users/{member_id}")
    assert detail.status_code == 200
    assert "13 B" in detail.text
    assert "1 Datei" in detail.text
    assert "Freigaben" not in detail.text

    overview = client.get("/admin/users")
    assert "Speicher" in overview.text
    assert "13 B" in overview.text

    csrf_token = client.cookies["datahort_csrf"]
    mismatch = client.post(
        f"/admin/users/{member_id}/delete",
        data={"csrf_token": csrf_token, "confirmation": "wrong"},
    )
    assert mismatch.status_code == 422

    deleted = client.post(
        f"/admin/users/{member_id}/delete",
        data={"csrf_token": csrf_token, "confirmation": "member"},
        follow_redirects=False,
    )
    assert deleted.status_code == 303
    assert deleted.headers["location"].startswith("/admin/users?message=")
    assert client.get(f"/admin/users/{member_id}").status_code == 404
    assert client.get(f"/admin/apps/{app_id}").status_code == 404
    assert not stored_file.exists()


def test_admin_detail_marks_admin_and_cannot_delete_self(client: TestClient) -> None:
    admin_id = register(client, "admin")
    login(client, "admin")

    detail = client.get(f"/admin/users/{admin_id}")
    assert "Administrator" in detail.text
    assert "Dieser Benutzer besitzt Adminrechte." in detail.text
    assert "Benutzer dauerhaft löschen" not in detail.text

    csrf_token = client.cookies["datahort_csrf"]
    self_delete = client.post(
        f"/admin/users/{admin_id}/delete",
        data={"csrf_token": csrf_token, "confirmation": "admin"},
    )
    assert self_delete.status_code == 422


def test_admin_manages_grants_on_app_detail(client: TestClient) -> None:
    admin_id = register(client, "admin")
    login(client, "admin")
    grant = create_grant(client)
    app_id = grant["app_id"]
    headers = {"X-Datahort-User": admin_id}
    collection = client.post(
        f"/api/v1/apps/{app_id}/collections",
        headers=headers,
        json={"slug": "entries", "type": "entries", "attributes": {}},
    )
    assert collection.status_code == 201
    for record_type in ("board", "board", "note"):
        record = client.post(
            f"/api/v1/apps/{app_id}/collections/entries/records",
            headers=headers,
            json={"type": record_type, "attributes": {}},
        )
        assert record.status_code == 201
    upload = client.post(
        f"/api/v1/apps/{app_id}/files",
        headers=headers,
        files={"upload": ("example.txt", b"hello storage", "text/plain")},
    )
    assert upload.status_code == 201

    apps = client.get("/admin/apps")
    assert "Notebook" in apps.text
    assert ">Freigaben</a>" not in apps.text
    assert "Origin" in apps.text
    assert "Entries" in apps.text
    assert "<td>5</td>" in apps.text
    assert "read/write" in apps.text
    assert "none" in apps.text
    assert "Speicher" in apps.text
    assert "https://notetool.xyz" in apps.text
    assert "13 B" in apps.text

    app = client.get(f"/admin/apps/{app_id}")
    assert "Origin-Berechtigungen" in app.text
    assert "<th>Type</th><th>Count</th>" in app.text
    assert "<td>board</td><td>2</td>" in app.text
    assert "<td>note</td><td>1</td>" in app.text
    assert "<th>Count</th><th>Gesamtgröße</th>" in app.text
    assert "<tr><td>1</td><td>13 B</td></tr>" in app.text
    assert "<td>read/write</td>" in app.text
    assert "https://notetool.xyz" in app.text
    assert "Bearbeiten" in app.text

    csrf_token = client.cookies["datahort_csrf"]
    edit_page = client.get(f"/admin/apps/{app_id}/grants/{grant['grant_id']}/edit")
    assert edit_page.status_code == 200
    assert "Freigabe bearbeiten" in edit_page.text
    edited = client.post(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/edit",
        data={
            "csrf_token": csrf_token,
            "max_storage_mb": "2.5",
        },
        follow_redirects=False,
    )
    assert edited.status_code == 303
    updated_app = client.get(f"/admin/apps/{app_id}")
    assert "2.5 MB" in updated_app.text
    updated_edit_page = client.get(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/edit"
    )
    assert "Maximaler Speicher für den App-Datenbereich in MB" in updated_edit_page.text
    assert 'value="2.5"' in updated_edit_page.text

    new_origin_page = client.get(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/origins/new"
    )
    assert new_origin_page.status_code == 200
    assert "Origin hinzufügen" in new_origin_page.text
    added_origin = client.post(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/origins",
        data={
            "csrf_token": csrf_token,
            "origin": "https://changed.example",
            "db_access": "read",
            "files_access": "write",
        },
        follow_redirects=False,
    )
    assert added_origin.status_code == 303
    origins_page = client.get(f"/admin/apps/{app_id}")
    assert "Origin-Berechtigungen" in origins_page.text
    assert "https://changed.example" in origins_page.text
    assert "https://notetool.xyz" in origins_page.text
    changed_origin_match = re.search(
        r"https://changed\.example.*?/origins/([^/]+)/edit", origins_page.text, re.DOTALL
    )
    assert changed_origin_match is not None
    changed_origin_id = changed_origin_match.group(1)
    origin_edit_page = client.get(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/origins/{changed_origin_id}/edit"
    )
    assert "Origin bearbeiten" in origin_edit_page.text
    changed_rule = client.post(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/origins/{changed_origin_id}/edit",
        data={
            "csrf_token": csrf_token,
            "origin": "https://changed.example",
            "db_access": "read",
            "files_access": "none",
        },
        follow_redirects=False,
    )
    assert changed_rule.status_code == 303
    token_headers = {
        "Authorization": f"Bearer {grant['credential']}",
        "Origin": "https://changed.example",
    }
    assert client.get(f"/api/v1/apps/{app_id}", headers=token_headers).status_code == 200
    assert (
        client.get(
            f"/api/v1/apps/{app_id}",
            headers={**token_headers, "Origin": "https://evil.example"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/apps/{app_id}/collections",
            headers=token_headers,
            json={"slug": "blocked", "type": "blocked", "attributes": {}},
        ).status_code
        == 403
    )

    files_enabled = client.post(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/origins/{changed_origin_id}/edit",
        data={
            "csrf_token": csrf_token,
            "origin": "https://changed.example",
            "db_access": "read",
            "files_access": "write",
        },
        follow_redirects=False,
    )
    assert files_enabled.status_code == 303

    quota_update = client.post(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/edit",
        data={"csrf_token": csrf_token, "max_storage_mb": "0.00001"},
        follow_redirects=False,
    )
    assert quota_update.status_code == 303
    quota_exceeded = client.post(
        f"/api/v1/apps/{app_id}/files",
        headers=token_headers,
        files={"upload": ("too-much.txt", b"x", "text/plain")},
    )
    assert quota_exceeded.status_code == 413

    delete_origin_page = client.get(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/origins/{changed_origin_id}/delete"
    )
    assert delete_origin_page.status_code == 200
    assert "Origin entfernen" in delete_origin_page.text
    deleted_origin = client.post(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/origins/{changed_origin_id}/delete",
        data={"csrf_token": csrf_token},
        follow_redirects=False,
    )
    assert deleted_origin.status_code == 303
    assert "https://changed.example" not in client.get(f"/admin/apps/{app_id}").text
    assert client.get(f"/api/v1/apps/{app_id}", headers=token_headers).status_code == 403

    wrong_app = client.post(
        f"/admin/apps/not-the-app/grants/{grant['grant_id']}/revoke",
        data={"csrf_token": csrf_token},
    )
    assert wrong_app.status_code == 404

    revoke_page = client.get(f"/admin/apps/{app_id}/grants/{grant['grant_id']}/revoke")
    assert revoke_page.status_code == 200
    assert "Die Freigabe bleibt als Verlauf gespeichert." in revoke_page.text
    revoked = client.post(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/revoke",
        data={"csrf_token": csrf_token},
        follow_redirects=False,
    )
    assert revoked.status_code == 303
    revoked_app = client.get(f"/admin/apps/{app_id}")
    assert "Widerrufen" in revoked_app.text
    assert ">Aktivieren</a>" in revoked_app.text
    assert ">Löschen</a>" in revoked_app.text
    original_token_headers = {
        "Authorization": f"Bearer {grant['credential']}",
        "Origin": "https://notetool.xyz",
    }
    assert (
        client.get(f"/api/v1/apps/{app_id}", headers=original_token_headers).status_code
        == 401
    )

    activate_page = client.get(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/activate"
    )
    assert activate_page.status_code == 200
    assert "zuvor widerrufene Tokens werden wieder aktiviert" in activate_page.text
    activated = client.post(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/activate",
        data={"csrf_token": csrf_token},
        follow_redirects=False,
    )
    assert activated.status_code == 303
    assert (
        client.get(f"/api/v1/apps/{app_id}", headers=original_token_headers).status_code
        == 200
    )

    delete_page = client.get(f"/admin/apps/{app_id}/grants/{grant['grant_id']}/delete")
    assert delete_page.status_code == 200
    assert "App-Daten bleiben erhalten." in delete_page.text
    deleted = client.post(
        f"/admin/apps/{app_id}/grants/{grant['grant_id']}/delete",
        data={"csrf_token": csrf_token},
        follow_redirects=False,
    )
    assert deleted.status_code == 303
    assert "Keine Freigabe." in client.get(f"/admin/apps/{app_id}").text

    reconnected = create_grant(client)
    assert reconnected["app_id"] == app_id
