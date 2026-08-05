# Erste Datenstruktur anlegen

Dieses Beispiel erstellt eine kleine Todo-Datenstruktur mit Konfiguration,
Aufgaben und einer Markdown-Datei.

## 1. Stack starten

```bash
cp .env.example .env
docker compose up --build -d --wait
```

Prüfen:

```bash
curl http://localhost:8000/api/v1/health
```

Erwartete Antwort:

```json
{"status":"ok"}
```

Swagger ist anschließend unter <http://localhost:8000/docs> erreichbar.

## 2. Entwicklungsidentität festlegen

Alle folgenden Requests verwenden:

```http
X-Datahort-User: jonas
X-Datahort-App: todo
```

Der App-Header muss beim Erstellen einer App mit deren `slug` übereinstimmen.

## 3. App anlegen

```bash
curl -X POST http://localhost:8000/api/v1/apps \
  -H 'Content-Type: application/json' \
  -H 'X-Datahort-User: jonas' \
  -H 'X-Datahort-App: todo' \
  -d '{
    "slug": "todo",
    "name": "Meine Todo-App"
  }'
```

Die Antwort enthält eine `id`. Sie wird in den folgenden URLs als `<app_id>`
eingesetzt.

## 4. Collections definieren

### Aufgaben

```bash
curl -X POST http://localhost:8000/api/v1/apps/<app_id>/collections \
  -H 'Content-Type: application/json' \
  -H 'X-Datahort-User: jonas' \
  -H 'X-Datahort-App: todo' \
  -d '{
    "name": "tasks",
    "schema_data": {
      "type": "object",
      "required": ["title", "completed"],
      "properties": {
        "title": {"type": "string"},
        "completed": {"type": "boolean"},
        "due_at": {"type": ["string", "null"], "format": "date-time"}
      }
    }
  }'
```

### Systemkonfiguration

```bash
curl -X POST http://localhost:8000/api/v1/apps/<app_id>/collections \
  -H 'Content-Type: application/json' \
  -H 'X-Datahort-User: jonas' \
  -H 'X-Datahort-App: todo' \
  -d '{"name":"system"}'
```

`schema_data` dokumentiert das erwartete Record-JSON. In Version 0.1 wird es
noch nicht zur serverseitigen Validierung verwendet.

## 5. Konfiguration speichern

Konfigurationen sind normale Records. Ein stabiler `key` verhindert, dass eine
App den Datensatz anhand seiner zufälligen ID kennen muss.

```bash
curl -X POST http://localhost:8000/api/v1/apps/<app_id>/collections/system/records \
  -H 'Content-Type: application/json' \
  -H 'X-Datahort-User: jonas' \
  -H 'X-Datahort-App: todo' \
  -d '{
    "type": "config",
    "key": "settings",
    "data": {
      "default_view": "today",
      "show_completed": false
    }
  }'
```

Abrufen lässt sie sich über die Listenroute:

```bash
curl 'http://localhost:8000/api/v1/apps/<app_id>/collections/system/records?type=config&key=settings' \
  -H 'X-Datahort-User: jonas' \
  -H 'X-Datahort-App: todo'
```

## 6. Aufgabe anlegen

```bash
curl -X POST http://localhost:8000/api/v1/apps/<app_id>/collections/tasks/records \
  -H 'Content-Type: application/json' \
  -H 'X-Datahort-User: jonas' \
  -H 'X-Datahort-App: todo' \
  -d '{
    "type": "task",
    "data": {
      "title": "Datahort ausprobieren",
      "completed": false,
      "due_at": "2026-08-10T18:00:00+02:00"
    }
  }'
```

Eine Aktualisierung ersetzt nur die im PATCH-Body genannten äußeren Felder.
Wird `data` gesendet, ersetzt es das bisherige `data`-Objekt vollständig:

```bash
curl -X PATCH http://localhost:8000/api/v1/records/<record_id> \
  -H 'Content-Type: application/json' \
  -H 'X-Datahort-User: jonas' \
  -H 'X-Datahort-App: todo' \
  -d '{
    "data": {
      "title": "Datahort ausprobieren",
      "completed": true,
      "due_at": "2026-08-10T18:00:00+02:00"
    }
  }'
```

## 7. Markdown-Datei hochladen

```bash
curl -X POST http://localhost:8000/api/v1/apps/<app_id>/files \
  -H 'X-Datahort-User: jonas' \
  -H 'X-Datahort-App: todo' \
  -F 'logical_path=docs/README.md' \
  -F 'upload=@README.md;type=text/markdown'
```

Die Antwort enthält beispielsweise:

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "original_name": "README.md",
  "logical_path": "docs/README.md",
  "mime_type": "text/markdown",
  "reference": "datahort-file://550e8400-e29b-41d4-a716-446655440000"
}
```

Der Inhalt wird über folgenden Endpunkt geladen:

```bash
curl http://localhost:8000/api/v1/files/<file_id>/content \
  -H 'X-Datahort-User: jonas' \
  -H 'X-Datahort-App: todo'
```

## 8. Daten listen

```bash
curl 'http://localhost:8000/api/v1/apps/<app_id>/collections/tasks/records?type=task&limit=50' \
  -H 'X-Datahort-User: jonas' \
  -H 'X-Datahort-App: todo'
```

Eine Listenantwort besitzt immer diese Form:

```json
{
  "items": [],
  "next_cursor": null
}
```

Ist `next_cursor` gesetzt, wird dessen Wert beim nächsten Request als
`cursor=<next_cursor>` übergeben.

