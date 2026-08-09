# API-Konventionen

## Basis-URL und Versionierung

Alle fachlichen Endpunkte beginnen mit:

```text
/api/v1
```

Breaking Changes erhalten später eine neue Hauptversion. Ergänzende Felder und
neue optionale Endpunkte können innerhalb von `v1` erscheinen.

## Entwicklungsheader

Aktuell ist bei allen fachlichen Endpunkten ein Header erforderlich:

```http
X-Datahort-User: jonas
```

Ausnahmen sind der Healthcheck und die Dokumentationsendpunkte. Der Header
ist ausschließlich für lokale Debug-Skripte vorgesehen. Reguläre Apps nutzen
Datahort Connect und senden ihr Credential als Bearer-Token. Die App wird über die
App-ID im URL-Pfad bestimmt.

## IDs und Slugs

- Datenbankobjekte erhalten nicht erratbare UUIDs.
- App-, Collection- und optionale Record-Slugs sowie Typen bestehen aus
  Kleinbuchstaben, Zahlen und einzelnen Bindestrichen.
- Clients sollten IDs als opaque Strings behandeln und nicht zerlegen.

## HTTP-Statuscodes

| Code | Bedeutung |
| --- | --- |
| `200` | Lesen oder Ändern erfolgreich |
| `201` | Ressource erstellt |
| `204` | Löschen erfolgreich, kein Response-Body |
| `401` | Entwicklungsheader fehlen |
| `404` | Ressource existiert nicht oder gehört zu einem anderen Kontext |
| `409` | Eindeutiger Name oder Pfad ist bereits vergeben |
| `413` | Datei überschreitet das Upload-Limit |
| `422` | Request-Daten sind ungültig |

## PATCH-Verhalten

PATCH verändert nur die auf oberster Ebene gesendeten Felder. Das JSON-Objekt
`attributes` wird dabei vollständig ersetzt und nicht rekursiv zusammengeführt.

Vorher:

```json
{"attributes":{"title":"Aufgabe","completed":false,"priority":"high"}}
```

PATCH:

```json
{"attributes":{"completed":true}}
```

Nachher:

```json
{"attributes":{"completed":true}}
```

Ein Client muss deshalb vor einer Teiländerung den bisherigen Inhalt laden und
das vollständige neue `attributes`-Objekt senden.

## Löschen

Records und Files werden zunächst logisch gelöscht. Sie erhalten ein
`deleted_at`, werden aber nicht mehr über die normalen Endpunkte ausgeliefert.
App- und Collection-Löschungen sind derzeit physische Löschungen und sollten
von Clients bewusst verwendet werden.

## Listen und Cursor

Records werden absteigend nach `updated_at` und anschließend nach `id`
sortiert. Unterstützte Filter:

```text
type
slug
visibility
updated_after
limit (1 bis 100)
cursor
```

Antwort:

```json
{
  "items": [],
  "next_cursor": null
}
```

Wenn `next_cursor` nicht `null` ist, wird der Wert unverändert in den nächsten
Request übernommen. Clients sollten keine eigene Bedeutung aus dem Cursor
ableiten.

## Datei-Uploads

Uploads verwenden `multipart/form-data`:

```text
upload        Pflicht, Dateiinhalt
logical_path  optional, relativer Pfad innerhalb der App
record_id     optional, Verknüpfung mit einem Record derselben App
```

Ohne `logical_path` wird der bereinigte Originaldateiname verwendet. Absolute
Pfade und `..` werden abgelehnt. Ein logischer Pfad ist pro Nutzer und App
eindeutig.

Die Standardgrenze beträgt 25 MiB und kann über
`DATAHORT_MAX_UPLOAD_BYTES` geändert werden.

## OpenAPI

- Swagger UI: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>
- Schema: <http://localhost:8000/openapi.json>

Das OpenAPI-Schema kann zur Generierung typisierter Clients verwendet werden.
Ein generierter Client ersetzt jedoch nicht die konzeptionelle Dokumentation
in diesem Ordner.
