from fastapi.testclient import TestClient


def test_record_lifecycle(
    client: TestClient,
    headers: dict[str, str],
    app_id: str,
    collection_id: str,
) -> None:
    create_response = client.post(
        f"/api/v1/apps/{app_id}/collections/tasks/records",
        headers=headers,
        json={
            "type": "task",
            "slug": "groceries",
            "attributes": {"title": "Einkaufen", "completed": False},
        },
    )
    assert create_response.status_code == 201
    record = create_response.json()
    assert record["owner_id"] == "jonas"
    assert record["collection_id"] == collection_id
    assert record["visibility"] == "private"

    list_response = client.get(
        f"/api/v1/apps/{app_id}/collections/tasks/records?type=task", headers=headers
    )
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()["items"]] == [record["id"]]

    slug_response = client.get(
        f"/api/v1/apps/{app_id}/collections/tasks/records?slug=groceries", headers=headers
    )
    assert [item["id"] for item in slug_response.json()["items"]] == [record["id"]]

    update_response = client.patch(
        f"/api/v1/records/{record['id']}",
        headers=headers,
        json={"attributes": {"title": "Einkaufen", "completed": True}},
    )
    assert update_response.status_code == 200
    assert update_response.json()["attributes"]["completed"] is True

    delete_response = client.delete(f"/api/v1/records/{record['id']}", headers=headers)
    assert delete_response.status_code == 204
    assert client.get(f"/api/v1/records/{record['id']}", headers=headers).status_code == 404


def test_other_user_cannot_read_record(
    client: TestClient,
    headers: dict[str, str],
    app_id: str,
    collection_id: str,
) -> None:
    response = client.post(
        f"/api/v1/apps/{app_id}/collections/tasks/records",
        headers=headers,
        json={"type": "task", "attributes": {"title": "Privat"}},
    )
    record_id = response.json()["id"]
    other_headers = {"X-Datahort-User": "martina"}

    assert client.get(f"/api/v1/records/{record_id}", headers=other_headers).status_code == 404


def test_identity_header_is_required(client: TestClient) -> None:
    response = client.get("/api/v1/apps")

    assert response.status_code == 401


def test_record_slug_is_optional_and_unique_within_collection(
    client: TestClient,
    headers: dict[str, str],
    app_id: str,
    collection_id: str,
) -> None:
    endpoint = f"/api/v1/apps/{app_id}/collections/tasks/records"
    payload = {"type": "note", "slug": "welcome", "attributes": {"text": "Hallo"}}

    assert client.post(endpoint, headers=headers, json=payload).status_code == 201
    assert client.post(endpoint, headers=headers, json=payload).status_code == 409
    assert (
        client.post(
            endpoint,
            headers=headers,
            json={"type": "note", "attributes": {"text": "Ohne Slug"}},
        ).status_code
        == 201
    )


def test_record_type_must_be_url_safe(
    client: TestClient, headers: dict[str, str], app_id: str, collection_id: str
) -> None:
    response = client.post(
        f"/api/v1/apps/{app_id}/collections/tasks/records",
        headers=headers,
        json={"type": "Sticky Note", "attributes": {}},
    )

    assert response.status_code == 422
