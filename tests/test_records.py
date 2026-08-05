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
            "key": "groceries",
            "data": {"title": "Einkaufen", "completed": False},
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

    update_response = client.patch(
        f"/api/v1/records/{record['id']}",
        headers=headers,
        json={"data": {"title": "Einkaufen", "completed": True}},
    )
    assert update_response.status_code == 200
    assert update_response.json()["data"]["completed"] is True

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
        json={"type": "task", "data": {"title": "Privat"}},
    )
    record_id = response.json()["id"]
    other_headers = {"X-Datahort-User": "martina", "X-Datahort-App": "todo"}

    assert client.get(f"/api/v1/records/{record_id}", headers=other_headers).status_code == 404


def test_identity_headers_are_required(client: TestClient) -> None:
    response = client.get("/api/v1/apps")

    assert response.status_code == 401
