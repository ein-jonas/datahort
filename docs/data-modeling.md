# Daten modellieren

## Grundregel

Eine Datenstruktur wird nicht als neue SQL-Tabelle angelegt. Sie wird aus einer
App, wenigen Collections und Records mit stabilen Typen aufgebaut:

```text
App          fachlicher und sicherheitsrelevanter Namensraum
Collection   Gruppe gleichartiger Daten
type         Record-Variante innerhalb einer Collection
key          optionaler stabiler logischer Schlüssel
data         anwendungsspezifischer JSON-Inhalt
File         größere oder binäre Inhalte
```

## Was als festes Feld gespeichert wird

Datahort hält nur Felder außerhalb von `data`, die fast jede Anwendung für
Isolation, Filterung oder Lifecycle benötigt:

```text
owner_id
collection_id
type
key
visibility
created_at
updated_at
deleted_at
```

Titel, Status, Termine, Tags und sonstige App-Felder gehören in `data`.

## Collections sinnvoll schneiden

Eine Collection sollte eine fachlich zusammengehörige und gemeinsam gelistete
Gruppe repräsentieren.

Gut:

```text
todo/tasks
todo/projects
todo/system
calendar/events
notes/notes
```

Unnötig kleinteilig:

```text
todo/open-tasks
todo/completed-tasks
todo/high-priority-tasks
```

Status oder Priorität sind Eigenschaften eines Records und sollten über dessen
`data` beziehungsweise später unterstützte Filter abgebildet werden.

## Wann `type` verwendet wird

`type` beschreibt die Bedeutung eines Records. Mehrere verwandte Typen können
in derselben Collection liegen:

```json
{
  "type": "note",
  "data": {"title": "Idee", "content": "..."}
}
```

```json
{
  "type": "markdown",
  "data": {"title": "Dokumentation", "content": "# Überschrift"}
}
```

Wenn zwei Typen fast nie gemeinsam gelistet oder bearbeitet werden, sind
getrennte Collections meist klarer.

## Wann `key` verwendet wird

Records erhalten grundsätzlich eine zufällige `id`. `key` ist zusätzlich
sinnvoll, wenn ein Record eine eindeutige fachliche Rolle besitzt:

```text
type=config, key=settings
type=profile, key=default
type=document, key=readme
```

Für gewöhnliche Aufgaben, Termine oder Notizen ist kein `key` nötig.

Version 0.1 erzwingt die Eindeutigkeit eines Keys noch nicht. Eine App sollte
deshalb beim Schreiben selbst sicherstellen, dass sie nicht mehrere
Konfigurationen mit demselben Schlüssel anlegt.

## Konfigurationen

App-Konfigurationen sind normale Records in einer `system`-Collection:

```json
{
  "type": "config",
  "key": "settings",
  "data": {
    "theme": "system",
    "start_of_week": "monday"
  }
}
```

Nutzerbezogene Einstellungen und globale App-Definitionen sollten nicht
vermischt werden. Später kann bei Bedarf ein eigener Record-Typ dafür ergänzt
werden.

## Termine

Zeitpunkte werden als ISO-8601-Strings mit Zeitzone gespeichert:

```json
{
  "type": "event",
  "data": {
    "title": "Besprechung",
    "start_at": "2026-08-10T10:00:00+02:00",
    "end_at": "2026-08-10T11:00:00+02:00",
    "all_day": false
  }
}
```

Die Anwendung entscheidet, welche Felder verpflichtend sind. `schema_data`
kann diese Entscheidung dokumentieren.

## Markdown und Dateien

Für Markdown bestehen zwei Möglichkeiten:

### Editierbarer Inhalt als Record

```json
{
  "type": "markdown",
  "key": "readme",
  "data": {
    "title": "Dokumentation",
    "content": "# Datahort\n\n![Bild](datahort-file://<file_id>)"
  }
}
```

Das ist für einen integrierten Editor geeignet. Der Markdown-Text lässt sich
wie andere strukturierte Daten lesen und aktualisieren.

### Originaldatei als File

Eine vorhandene `.md`-Datei kann unverändert als File hochgeladen werden. Das
ist für Import, Export oder externe Bearbeitung geeignet.

Eine App kann auch beides kombinieren: editierbarer Markdown-Record plus
angehängte Bilder und Dokumente als Files.

## Dateiverweise auflösen

Ein Editor erkennt das Schema `datahort-file://` und lädt den Inhalt anhand der
ID:

```text
datahort-file://<file_id>
          |
          v
GET /api/v1/files/<file_id>/content
```

Der sichtbare Dateiname darf sich ändern, ohne dass die Referenz ungültig wird.
Der `logical_path` dient der nutzerfreundlichen Navigation und einem späteren
portablen Export.

## Grenzen des generischen Modells

Das Modell eignet sich für kleinere persönliche Apps, deren Hauptzugriffe über
App, Collection, Typ und Zeit erfolgen. Es ist nicht für komplexe relationale
Abfragen, große Wissensgraphen, Warenwirtschaft oder analytische Datenbanken
gedacht.

Wenn eine App viele serverseitige Abfragen in beliebigen JSON-Feldern benötigt,
ist ein eigenes fachliches Backend wahrscheinlich die bessere Wahl.

