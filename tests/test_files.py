from fastapi.testclient import TestClient


def test_markdown_file_upload_and_download(
    client: TestClient, headers: dict[str, str], app_id: str
) -> None:
    content = b"# Datahort\n\n![Diagram](datahort-file://example)\n"
    response = client.post(
        f"/api/v1/apps/{app_id}/files",
        headers=headers,
        data={"logical_path": "docs/README.md"},
        files={"upload": ("README.md", content, "text/markdown")},
    )

    assert response.status_code == 201
    metadata = response.json()
    assert metadata["original_name"] == "README.md"
    assert metadata["logical_path"] == "docs/README.md"
    assert metadata["reference"] == f"datahort-file://{metadata['id']}"

    download = client.get(f"/api/v1/files/{metadata['id']}/content", headers=headers)
    assert download.status_code == 200
    assert download.content == content
    assert download.headers["content-type"].startswith("text/markdown")


def test_logical_path_rejects_parent_traversal(
    client: TestClient, headers: dict[str, str], app_id: str
) -> None:
    response = client.post(
        f"/api/v1/apps/{app_id}/files",
        headers=headers,
        data={"logical_path": "../README.md"},
        files={"upload": ("README.md", b"unsafe", "text/markdown")},
    )

    assert response.status_code == 422
