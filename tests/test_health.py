from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_openapi_uses_stable_operation_ids(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    operation_ids = {
        operation["operationId"]
        for methods in schema["paths"].values()
        for operation in methods.values()
    }

    assert operation_ids == {
        "create_app",
        "create_collection",
        "create_record",
        "delete_app",
        "delete_collection",
        "delete_file",
        "delete_record",
        "download_file",
        "get_app",
        "get_collection",
        "get_file",
        "get_record",
        "health",
        "list_apps",
        "list_collections",
        "list_records",
        "update_app",
        "update_collection",
        "update_record",
        "upload_file",
        "register_user",
        "login_user",
        "logout_user",
        "start_connect",
        "exchange_code",
        "list_grants",
        "revoke_grant",
    }


def test_cors_allows_any_origin(client: TestClient) -> None:
    origin = "http://datahort:1"

    response = client.get("/api/v1/health", headers={"Origin": origin})
    preflight = client.options(
        "/api/v1/apps",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "X-Datahort-User",
        },
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "*"
    assert preflight.status_code == 200
    assert preflight.headers["Access-Control-Allow-Origin"] == "*"
    assert preflight.headers["Access-Control-Allow-Methods"]
    assert preflight.headers["Access-Control-Allow-Headers"] == "X-Datahort-User"
