# Datahort

Datahort is a small REST backend for records and files used by personal apps.
The first version focuses on validating the generic data model without OAuth.

## Start locally

```bash
cp .env.example .env
docker compose up --build
```

The API is available at <http://localhost:8000>, with interactive documentation
at <http://localhost:8000/docs>.

Development requests use temporary identity headers:

```text
X-Datahort-User: jonas
X-Datahort-App: todo
```

These headers are intentionally development-only and are not authentication.

## Run tests

```bash
poetry install
poetry run pytest
poetry run ruff check .
```

See [BACKEND_SKETCH.md](BACKEND_SKETCH.md) for architecture and scope.

