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
oder `calendar`. Sie gehört einem lokalen Datahort-Benutzer. Eine über Datahort
Connect freigegebene Anwendung erhält nur Zugriff auf ihren eigenen
App-Namensraum.

### Collection

Eine Collection ist ein Einstiegspunkt und die feste Gruppierungsgrenze. Sie
besitzt einen URL-tauglichen `slug`, einen fachlichen `type` und freie
`attributes`. So können beispielsweise mehrere Collections vom Typ `board`
existieren und gemeinsam als Board-Übersicht geladen werden.

### Record

Ein Record enthält wenige feste Metadaten und ein flexibles `attributes`-Objekt:

```json
{
  "type": "task",
  "slug": "buy-milk",
  "visibility": "private",
  "attributes": {
    "title": "Milch kaufen",
    "completed": false
  }
}
```

Feste Spalten ermöglichen Isolation, Filterung und Lifecycle-Verwaltung. Alle
anwendungsspezifischen Felder bleiben im JSON-Objekt `attributes`. Ein Slug ist
optional; die von der API erzeugte ID bleibt die technische Identität.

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
1. Client sendet Session-Cookie, Bearer-Credential oder öffentliche Grant-ID.
2. FastAPI validiert Header, Pfad und JSON-Daten mit Pydantic.
3. Die API prüft Eigentümer, App-Zuordnung, Scopes, Origin und Limits.
4. SQLAlchemy liest oder verändert MariaDB.
5. Pydantic erzeugt die definierte API-Antwort.
```

Für lokale Debug-Skripte bleibt vorübergehend verfügbar:

```http
X-Datahort-User: jonas
```

Dieser Header ist kein Sicherheitsmechanismus und muss im öffentlichen Betrieb
mit `DATAHORT_ALLOW_DEVELOPMENT_IDENTITY=false` abgeschaltet werden. Reguläre
Apps verwenden Datahort Connect; Details stehen in
[Login und Datahort Connect](datahort-connect.md). Ein anderer Nutzer erhält für
fremde Ressourcen weiterhin eine `404`-Antwort, damit deren Existenz nicht
offengelegt wird.
