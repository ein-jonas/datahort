from fastapi.testclient import TestClient


def test_collection_lifecycle_and_type_filter(
    client: TestClient, headers: dict[str, str], app_id: str
) -> None:
    create_response = client.post(
        f"/api/v1/apps/{app_id}/collections",
        headers=headers,
        json={
            "slug": "project-board",
            "type": "board",
            "attributes": {"name": "Projektboard"},
        },
    )
    assert create_response.status_code == 201
    collection = create_response.json()
    assert collection["attributes"] == {"name": "Projektboard"}

    list_response = client.get(
        f"/api/v1/apps/{app_id}/collections?type=board", headers=headers
    )
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()] == [collection["id"]]

    update_response = client.patch(
        f"/api/v1/apps/{app_id}/collections/project-board",
        headers=headers,
        json={"slug": "roadmap", "attributes": {"name": "Roadmap"}},
    )
    assert update_response.status_code == 200
    assert update_response.json()["slug"] == "roadmap"
    assert update_response.json()["attributes"] == {"name": "Roadmap"}
    assert (
        client.get(
            f"/api/v1/apps/{app_id}/collections/project-board", headers=headers
        ).status_code
        == 404
    )


def test_collection_slug_must_be_unique_per_app(
    client: TestClient, headers: dict[str, str], app_id: str, collection_id: str
) -> None:
    response = client.post(
        f"/api/v1/apps/{app_id}/collections",
        headers=headers,
        json={"slug": "tasks", "type": "archive"},
    )

    assert response.status_code == 409


def test_collection_identifiers_are_url_safe(
    client: TestClient, headers: dict[str, str], app_id: str
) -> None:
    response = client.post(
        f"/api/v1/apps/{app_id}/collections",
        headers=headers,
        json={"slug": "My Board", "type": "board"},
    )

    assert response.status_code == 422
