# Datahort-Entwicklerdokumentation

Diese Dokumentation erklärt, wie Datahort aufgebaut ist und wie eine Anwendung
ihre Datenstruktur über die REST-API anlegt. Die interaktive Swagger-Oberfläche
unter <http://localhost:8000/docs> ergänzt diese Texte als technische
Endpunktreferenz.

## Dokumentation und Swagger

Beide erfüllen unterschiedliche Aufgaben:

| Ort | Zweck |
| --- | --- |
| `docs/` | Konzepte, Abläufe, Modellierungsentscheidungen und vollständige Beispiele |
| `/docs` (Swagger UI) | Aktuelle Endpunkte, Parameter, Request-Schemas und direkt ausführbare Requests |
| `/openapi.json` | Maschinenlesbare Schnittstelle für Clients und Codegeneratoren |

Die Markdown-Dokumentation ist die Einführung. Swagger ist die Referenz, wenn
bereits bekannt ist, welcher Endpunkt gebraucht wird.

## Empfohlene Lesereihenfolge

1. [Systemüberblick](system-overview.md)
2. [Erste Datenstruktur anlegen](getting-started.md)
3. [Daten modellieren](data-modeling.md)
4. [API-Konventionen](api-conventions.md)
5. [Login und Datahort Connect](datahort-connect.md)
6. [Admin-Dashboard](admin-dashboard.md)

## Aktueller Entwicklungsstand

Datahort Version 0.1 bietet:

- Apps als isolierte Anwendungsbereiche
- Collections als fachliche Gruppen innerhalb einer App
- Records mit flexiblen JSON-Daten
- Dateien mit stabilen IDs und logischen Pfaden
- MariaDB-Migrationen
- automatisch erzeugte OpenAPI-Dokumentation
- lokale Benutzeranmeldung und widerrufbare App-Freigaben
- App-Token, API-Key und öffentliche Freigaben

Noch nicht enthalten ist ein vollständiger OAuth-Server. Der verbleibende
Entwicklungsheader ist kein Sicherheitsmechanismus und muss für einen
öffentlichen Betrieb abgeschaltet werden.
