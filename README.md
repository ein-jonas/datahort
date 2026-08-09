# Datahort

Datahort is a small REST backend for records and files used by personal apps.
It includes a local login and the deliberately small Datahort Connect protocol
for granting access without requiring a full OAuth installation.

## Start locally

```bash
cp .env.example .env
docker compose up --build
```

The API is available at <http://localhost:8000>, with interactive documentation
at <http://localhost:8000/docs>.

The developer guides in [`docs/`](docs/README.md) explain the system and show
how to create a complete application data structure. Swagger remains the
endpoint reference and interactive API client.

Create the first local account through `/auth/register-page` or the documented
`POST /auth/register` endpoint. Browser sessions use an HttpOnly cookie.

For temporary debugging, development requests can still use:

```text
X-Datahort-User: jonas
```

These headers are intentionally development-only and are not authentication.
Disable them in deployed environments with
`DATAHORT_ALLOW_DEVELOPMENT_IDENTITY=false`.

## Run tests

```bash
poetry install
poetry run pytest
poetry run ruff check .
```

See [BACKEND_SKETCH.md](BACKEND_SKETCH.md) for architecture and scope.

## Documentation

- [Developer documentation](docs/README.md)
- [System overview](docs/system-overview.md)
- [Create a data structure](docs/getting-started.md)
- [Data modeling guide](docs/data-modeling.md)
- [API conventions](docs/api-conventions.md)
- [Login and Datahort Connect](docs/datahort-connect.md)
- [Admin dashboard](docs/admin-dashboard.md)
