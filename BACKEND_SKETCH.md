# Datahort – Backend-Skizze

## Ziel der ersten Version

Datahort ist ein kleines, generisches Daten-Backend für persönliche Apps. Die
erste Version dient dazu, das Datenmodell und die REST-Schnittstelle lokal zu
testen. Anmeldung, OAuth, produktive Mandantensicherheit und öffentliche
Freigaben werden noch nicht implementiert, aber in der Struktur vorbereitet.

Die drei fachlichen Grundbausteine sind:

1. **Record** – strukturierte JSON-Daten wie Aufgaben, Notizen oder Termine
2. **File** – Binärdateien und ihre Metadaten
3. **Permission** – spätere Freigaben und öffentliche Links

## Technologieentscheidung

- Python 3.13
- Poetry für Abhängigkeiten und virtuelle Umgebung
- FastAPI für HTTP, Routing und OpenAPI-Dokumentation
- Pydantic v2 für Ein- und Ausgabemodelle
- SQLAlchemy 2 für die Datenbankabstraktion
- Alembic für versionierte Datenbankmigrationen
- MariaDB als SQL-Datenbank
- Pytest für API- und Datenbanktests
- Docker Compose für die lokale Umgebung

MariaDB wird PostgreSQL für den Prototyp vorgezogen, weil Datahort später auf
gewöhnlichem PHP-/Shared-Hosting laufen können soll. Die Anwendung greift nur
über SQLAlchemy auf die Datenbank zu und hält MariaDB-spezifisches SQL aus der
Fachlogik heraus. Das erleichtert sowohl einen späteren PHP-Port als auch einen
möglichen Wechsel zu PostgreSQL.

## Lokaler Stack

```text
Client / Swagger UI
        |
        | HTTP :8000
        v
+------------------------+
| Datahort API           |
| FastAPI + Pydantic     |
| SQLAlchemy + Alembic   |
+-----------+------------+
            |
            | SQL
            v
+------------------------+
| MariaDB                |
| persistentes Volume    |
+------------------------+

Dateien -> persistentes Datahort-Dateivolume
```

Der Compose-Projektname lautet `datahort`. Der Stack besteht zunächst aus zwei
Diensten:

- `api`: Datahort/FastAPI
- `database`: MariaDB

Ein separater Webserver oder Reverse Proxy ist lokal nicht nötig. Uvicorn kann
die FastAPI-Anwendung direkt bereitstellen. Später kann Caddy oder nginx davor
gesetzt werden, ohne die Anwendung zu ändern.

## Datenmodell

### apps

Eine logische Anwendung, beispielsweise `todo`, `calendar` oder `notes`.

```text
id              UUID/ULID, Primärschlüssel
slug            eindeutiger technischer Name
name            Anzeigename
created_at      UTC-Zeitstempel
updated_at      UTC-Zeitstempel
```

### collections

Eine App kann mehrere Sammlungen besitzen, beispielsweise `tasks`, `projects`
und `system`.

```text
id              UUID, Primärschlüssel
app_id          Fremdschlüssel auf apps
slug            lesbarer, innerhalb der App eindeutiger URL-Name
type            fachliche Art, z. B. board
attributes      freies JSON für Collection-Metadaten
created_at      UTC-Zeitstempel
updated_at      UTC-Zeitstempel

UNIQUE(app_id, slug)
```

### records

```text
id              UUID/ULID, Primärschlüssel
owner_id        vorerst frei gesetzte Test-ID
collection_id   Fremdschlüssel auf collections
type            z. B. task, note, event, config
slug            optionaler, innerhalb der Collection eindeutiger URL-Name
attributes      freies JSON
visibility      private | shared | public
created_at      UTC-Zeitstempel
updated_at      UTC-Zeitstempel
deleted_at      optionaler UTC-Zeitstempel
```

Wichtige Indizes:

```text
(owner_id, collection_id, type)
(collection_id, updated_at)
UNIQUE(collection_id, slug)
```

Fachliche Inhalte bleiben in `attributes`. Häufige Filter- und Sicherheitsfelder
liegen als echte Spalten vor. Dadurch muss Datahort weder pro App Tabellen
erzeugen noch anwendungsspezifische Migrationen ausführen.

### files

```text
id              UUID/ULID, Primärschlüssel
owner_id        vorerst frei gesetzte Test-ID
app_id          Fremdschlüssel auf apps
record_id       optionaler Fremdschlüssel auf records
original_name   ursprünglicher Dateiname
storage_name    serverseitiger zufälliger Name
mime_type       erkannter Medientyp
size_bytes      Dateigröße
checksum        SHA-256
created_at      UTC-Zeitstempel
deleted_at      optionaler UTC-Zeitstempel
```

Binärdaten werden nicht als Base64 in JSON und nicht als BLOB in der Datenbank
gespeichert. Lokal liegen sie in einem Docker-Volume; die Datenbank enthält nur
Metadaten.

### record_permissions (vorbereitet, zunächst noch ohne öffentliche API)

```text
id              UUID/ULID, Primärschlüssel
record_id       Fremdschlüssel auf records
subject_type    user | link | public
subject_id      Nutzer-ID oder zufällige Link-ID
permission      read | write
created_at      UTC-Zeitstempel
revoked_at      optionaler UTC-Zeitstempel
```

Sharing ist damit getrennt vom OAuth-/App-Zugriff. OAuth entscheidet später,
welche App im Namen eines Nutzers handeln darf; Permissions entscheiden, wer
einen konkreten Record lesen oder verändern darf.

## REST-Schnittstelle Version 1

Basis-Pfad: `/api/v1`

### System

```http
GET /health
```

### Apps

```http
POST   /apps
GET    /apps
GET    /apps/{app_id}
PATCH  /apps/{app_id}
DELETE /apps/{app_id}
```

### Collections

```http
POST   /apps/{app_id}/collections
GET    /apps/{app_id}/collections
GET    /apps/{app_id}/collections/{collection_slug}
PATCH  /apps/{app_id}/collections/{collection_slug}
DELETE /apps/{app_id}/collections/{collection_slug}
```

### Records

```http
POST   /apps/{app_id}/collections/{collection_slug}/records
GET    /apps/{app_id}/collections/{collection_slug}/records
GET    /records/{record_id}
PATCH  /records/{record_id}
DELETE /records/{record_id}
```

Die Listenroute unterstützt zunächst:

```text
type
slug
visibility
updated_after
limit
cursor
```

Beliebige SQL- oder JSON-Pfad-Abfragen werden bewusst nicht angeboten. So
bleibt die Schnittstelle klein, portabel und kontrollierbar.

### Files

```http
POST   /apps/{app_id}/files
GET    /files/{file_id}
GET    /files/{file_id}/content
DELETE /files/{file_id}
```

### Noch nicht in Version 1

```text
OAuth / Login / Sessions
App-Tokens und Scopes
Sharing-Endpunkte
öffentliche Links
Import / Export
JSON-Schema-Erzwingung
Suche in beliebigen attributes-Feldern
Quoten und Rate Limits
Hintergrundprozesse
```

## Testidentität ohne OAuth

Damit Mandantentrennung und App-Zuordnung bereits testbar sind, erwartet die
Entwicklungs-API vorläufig zwei Header:

```http
X-Datahort-User: jonas
```

Diese Header sind ausdrücklich nur ein lokaler Testmechanismus und kein
Sicherheitskonzept. Alle Datenbankabfragen werden trotzdem zentral auf die
Testidentität eingeschränkt. Später ersetzt eine Authentifizierungsschicht die
Header, ohne dass sich Record-, File- oder Permission-Services ändern müssen.

## Beispiel

```http
POST /api/v1/apps/<app_id>/collections/tasks/records
X-Datahort-User: jonas
Content-Type: application/json

{
  "type": "task",
  "slug": "groceries",
  "attributes": {
    "title": "Einkaufen",
    "completed": false,
    "due_at": "2026-08-10"
  }
}
```

Antwort:

```json
{
  "id": "01K...",
  "owner_id": "jonas",
  "collection_id": "01K...",
  "type": "task",
  "slug": "groceries",
  "attributes": {
    "title": "Einkaufen",
    "completed": false,
    "due_at": "2026-08-10"
  },
  "visibility": "private",
  "created_at": "2026-08-05T10:00:00Z",
  "updated_at": "2026-08-05T10:00:00Z"
}
```

## Vorgeschlagene Projektstruktur

```text
datahort/
├── compose.yaml
├── Dockerfile
├── pyproject.toml
├── poetry.lock
├── .env.example
├── alembic.ini
├── migrations/
├── src/datahort/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── api/
│   │   ├── dependencies.py
│   │   └── v1/
│   │       ├── apps.py
│   │       ├── collections.py
│   │       ├── records.py
│   │       └── files.py
│   ├── models/
│   ├── schemas/
│   ├── repositories/
│   └── services/
└── tests/
    ├── integration/
    └── unit/
```

Router behandeln HTTP, Services enthalten Fachregeln und Repositories kapseln
SQLAlchemy. Diese Trennung ist absichtlich etwas deutlicher als für eine kleine
FastAPI-Datei nötig: Sie macht das Verhalten später einfacher nach PHP zu
übertragen.

## Umsetzungsschritte

1. Docker-Compose-Stack, FastAPI-Grundgerüst und Healthcheck
2. SQLAlchemy-Modelle und erste Alembic-Migration
3. Apps und Collections CRUD
4. Records CRUD, Filter und Cursor-Paginierung
5. Datei-Upload und -Download
6. Integrations- und Isolationstests
7. danach Entscheidung über Sharing/Public API
8. erst danach Authentifizierung und App-Tokens

## PHP-Portierung

Der Prototyp sollte das fachliche Verhalten über OpenAPI und Integrationstests
festschreiben. Eine spätere PHP-Version kann beispielsweise Composer, Slim 4,
Doctrine DBAL und denselben MariaDB-Schemaentwurf verwenden. FastAPI bleibt in
dieser Phase die schnellere und für den Auftraggeber leichter wartbare Wahl;
ein direkter PHP-Start bringt derzeit keinen fachlichen Vorteil.
