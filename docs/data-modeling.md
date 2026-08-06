# Daten modellieren

## Grundmodell

Eine App besteht aus Collections und Records. Eine Collection ist ein
Einstiegspunkt und die einzige feste Gruppierung. Records sind die einzelnen
Einträge darin.

```text
App
└── Collection (slug, type, attributes)
    ├── Record (type, optionaler slug, attributes)
    └── Record (type, optionaler slug, attributes)
```

IDs, Eigentümer, Zuordnungen und Zeitstempel verwaltet ausschließlich die API.
Die Anwendung schreibt ihre eigenen Inhalte in `attributes`.

## Collections

Eine Collection besitzt:

- einen innerhalb der App eindeutigen `slug` als lesbaren URL-Namen,
- einen `type` für ihre fachliche Art,
- freie `attributes`, etwa Name, Beschreibung oder Darstellung.

Beispiel für ein Board als Einstiegspunkt:

```json
{
  "slug": "newsletter",
  "type": "board",
  "attributes": {
    "name": "Newsletter"
  }
}
```

Mehrere Collections dürfen denselben Typ haben. Dadurch liefert
`GET /apps/{app_id}/collections?type=board` die Board-Übersicht, während der
Slug `newsletter` direkt in einer URL verwendet werden kann.

## Records

Ein Record besitzt einen fachlichen `type`, einen optionalen lesbaren `slug`
und freie `attributes`:

```json
{
  "type": "note",
  "slug": "welcome",
  "attributes": {
    "title": "Willkommen",
    "detail": "...",
    "position": {"x": 120, "y": 80}
  }
}
```

Ein Record-Slug ist innerhalb seiner Collection eindeutig. Für Einträge, die
nur über ihre API-ID angesprochen werden, kann er weggelassen werden.

## Beziehungen und Wiederverwendung

Datahort schreibt keine feste Parent-Beziehung vor. Eine App legt Beziehungen
in `attributes` ab, beispielsweise:

```json
{
  "type": "stack",
  "attributes": {
    "title": "Ideen",
    "note_refs": ["<record_id>"]
  }
}
```

Damit kann die App selbst entscheiden, ob sie Inhalte kopiert oder nur auf
einen Record verweist. Collections und Records behalten trotzdem ihre von der
API geschützte Struktur.

## Änderungen an `attributes`

Ein PATCH ersetzt das komplette `attributes`-Objekt. Für eine Teiländerung
lädt der Client den aktuellen Stand, verändert ihn lokal und sendet das
vollständige Ergebnis. Datahort interpretiert oder durchsucht die enthaltenen
Felder zunächst nicht.

## Dateien

Große oder binäre Inhalte werden als Files gespeichert. In `attributes` kann
stabil über `datahort-file://<file_id>` darauf verwiesen werden. Der sichtbare
Dateiname darf sich ändern, ohne dass die Referenz ungültig wird.

## Bewusste Grenzen

Das Modell optimiert auf portable, KI-generierte und persönliche Apps mit
wenigen stabilen Regeln. Serverseitige Volltextsuche, dynamische JSON-Indizes,
Schema-Erzeugung und automatische Parent-Bäume gehören zunächst nicht zum
Modell. Solche Funktionen können später ergänzt werden, ohne das grundlegende
JSON-Format vorzeitig festzulegen.
