# Systemüberblick

## Was Datahort ist

Datahort ist ein kleines, generisches Backend für persönliche Anwendungen. Eine
Todo-, Kalender-, Notiz- oder Markdown-App muss keine eigenen SQL-Tabellen
anlegen. Sie beschreibt ihre fachliche Struktur mit Apps, Collections, Records
und Files.

```text
Nutzer
└── App: todo
    ├── Collection: tasks
    │   ├── Record: task
    │   └── Record: task
    ├── Collection: projects
    │   └── Record: project
    ├── Collection: system
    │   └── Record: config / settings
    └── Files
        └── docs/manual.md
```

## Komponenten

```text
Web-App / lokales Tool / API-Client
                  |
                  | HTTP + JSON
                  v
        Datahort API (FastAPI)
          |              |
          | SQL          | Dateioperationen
          v              v
       MariaDB      persistentes Volume
```

Der lokale Docker-Compose-Stack besteht aus:

- `datahort-api`: REST-API, Validierung und OpenAPI-Dokumentation
- `datahort-database`: MariaDB für strukturierte Daten und Dateimetadaten
- `datahort_database_data`: persistente SQL-Daten
- `datahort_file_data`: persistente Dateiinhalte

Beim Start führt der API-Container zuerst alle offenen Alembic-Migrationen aus
und startet anschließend FastAPI mit Uvicorn.

## Die vier Ebenen

### App

Eine App ist der oberste fachliche Namensraum, beispielsweise `todo`, `notes`
oder `calendar`. In der aktuellen Entwicklungsphase gehört eine App zu der in
`X-Datahort-User` angegebenen Testidentität.

### Collection

Eine Collection gruppiert gleichartige Records. Typische Namen sind `tasks`,
`events`, `notes`, `projects` oder `system`.

Eine Collection kann bereits ein `schema_data`-Objekt aufnehmen. Dieses wird
aktuell gespeichert und zurückgegeben, aber noch nicht serverseitig erzwungen.
Es kann deshalb als maschinenlesbare Dokumentation für eine App dienen.

### Record

Ein Record enthält wenige feste Metadaten und ein flexibles `data`-Objekt:

```json
{
  "type": "task",
  "key": "buy-milk",
  "visibility": "private",
  "data": {
    "title": "Milch kaufen",
    "completed": false
  }
}
```

Feste Spalten ermöglichen Isolation, Filterung und Lifecycle-Verwaltung. Alle
anwendungsspezifischen Felder bleiben im JSON-Objekt `data`.

### File

Dateien bestehen aus Metadaten in MariaDB und dem eigentlichen Inhalt im
Dateivolume. Der für Nutzer sichtbare Name und der interne Speichername werden
getrennt behandelt:

```text
original_name: README.md
logical_path:  docs/README.md
storage_name:  zufällige interne UUID
```

Markdown kann eine Datei stabil über ihre ID referenzieren:

```markdown
![Diagramm](datahort-file://550e8400-e29b-41d4-a716-446655440000)
```

Ein Editor löst diese Referenz zu
`GET /api/v1/files/{file_id}/content` auf. Ein späterer Export kann sie in einen
relativen Pfad wie `./images/diagram.png` umschreiben.

## Ablauf eines Requests

```text
1. Client sendet die Entwicklungsidentität.
2. FastAPI validiert Header, Pfad und JSON-Daten mit Pydantic.
3. Die API prüft Eigentümer und App-Zuordnung.
4. SQLAlchemy liest oder verändert MariaDB.
5. Pydantic erzeugt die definierte API-Antwort.
```

Die aktuelle Entwicklungsidentität:

```http
X-Datahort-User: jonas
```

Sie simuliert die spätere Authentifizierungsschicht. Ein anderer Nutzer erhält
für fremde Ressourcen eine `404`-Antwort, damit deren Existenz nicht offengelegt
wird. Die App-Zuordnung ergibt sich aus der App-ID im URL-Pfad.
