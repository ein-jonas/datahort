from fastapi.testclient import TestClient


def test_list_apps_returns_all_apps_for_user(
    client: TestClient, headers: dict[str, str], app_id: str
) -> None:
    second = client.post(
        "/api/v1/apps",
        headers=headers,
        json={"slug": "notes", "name": "Notes"},
    )
    assert second.status_code == 201

    response = client.get("/api/v1/apps", headers=headers)

    assert response.status_code == 200
    assert [app["slug"] for app in response.json()] == ["notes", "todo"]
    assert app_id in [app["id"] for app in response.json()]


def test_app_access_is_scoped_by_user(
    client: TestClient, headers: dict[str, str], app_id: str
) -> None:
    other_headers = {"X-Datahort-User": "martina"}

    assert client.get(f"/api/v1/apps/{app_id}", headers=other_headers).status_code == 404
    assert client.get("/api/v1/apps", headers=other_headers).json() == []
