# Login und Datahort Connect

Datahort verwaltet lokale Benutzerkonten. Passwörter verlassen die jeweilige
Datahort-Instanz nicht; sie werden mit `scrypt` gehasht. Nach der Anmeldung hält
der Browser nur ein `HttpOnly`-Session-Cookie. Das zufällige Session-Secret wird
in der Datenbank ausschließlich als SHA-256-Hash gespeichert.

## Verbindung einer App

Eine Browser-App erzeugt einen zufälligen `state`, einen PKCE-Verifier und
dessen SHA-256-Challenge. Anschließend öffnet sie beispielsweise:

```text
GET /connect/authorize
    ?app_name=Notetool
    &app_url=https://notetool.xyz
    &callback_url=https://notetool.xyz/datahort/callback
    &state=<zufälliger-wert>
    &code_challenge=<pkce-challenge>
    &scopes=db:read,db:write,files:read,files:write
```

Datahort verlangt HTTPS außerhalb von `localhost` und akzeptiert den Callback
nur auf demselben Origin wie die App-URL. Nach Login und Bestätigung erhält der
Callback ausschließlich einen zwei Minuten gültigen Einmalcode. Die App prüft
`state` und tauscht den Code mit dem ursprünglichen PKCE-Verifier aus:

```http
POST /api/v1/connect/token
Content-Type: application/json

{
  "code": "dhc_...",
  "code_verifier": "...",
  "callback_url": "https://notetool.xyz/datahort/callback"
}
```

Der Code kann nur einmal verwendet werden. Der resultierende Grant ist an den
App-Namensraum und die bestätigten Scopes gebunden. Pro Benutzer und App gibt
es genau eine Freigabe. Bei einer erneuten Verbindung werden App-Namensraum und
Grant wiederverwendet, bisherige Credentials widerrufen und ein neues
Credential ausgegeben.

## Zugangsarten

- `app_token`: automatisch ausgeliefertes Bearer-Token mit Präfix `dhat_`.
- `api_key`: langlebiges, einmal ausgeliefertes Bearer-Credential mit Präfix
  `dhak_`, insbesondere für CLI- und Backend-Nutzung.
- `public`: kein Secret. Requests geben die öffentliche Freigabe über
  `X-Datahort-Grant` an.

Private Credentials gehören in den HTTP-Header und niemals in eine URL:

```http
Authorization: Bearer dhat_...
```

Datahort speichert App-Tokens und API-Keys nur gehasht. Ein verlorenes
Credential kann nicht erneut angezeigt, sondern nur widerrufen und durch eine
neue Verbindung ersetzt werden.

## Scopes und Speicherlimit

Die verfügbaren Scopes sind `db:read`, `db:write`, `files:read` und
`files:write`. Ein Grant kann zusätzlich den gesamten Speicher des zugehörigen
App-Datenbereichs begrenzen. Beim Upload wird geprüft, ob die Summe der bereits
gespeicherten Dateien und der neuen Datei dieses Kontingent überschreiten würde.
Das globale technische Uploadlimit des Servers gilt weiterhin pro Anfrage.

## CORS

Browser-Origins sind eigene Berechtigungseinträge innerhalb eines Grants. Jede
Origin kann andere DB- und Files-Scopes besitzen. Requests mit `Origin`-Header
verwenden ausschließlich die Scopes des passenden Origin-Eintrags; unbekannte
Origins werden abgewiesen. Requests ohne `Origin`-Header verwenden die
Grant-Scopes, etwa für CLI- oder Backend-Clients. CORS ist eine zusätzliche
Browsergrenze und keine Authentifizierung.

## Freigaben verwalten

Angemeldete Eigentümer können ihre Freigaben auflisten und widerrufen:

```text
GET    /api/v1/grants
DELETE /api/v1/grants/{grant_id}
```

Beim Widerruf werden alle zugehörigen Credentials sofort deaktiviert.

## Produktion

Für einen öffentlichen Server sollten mindestens diese Werte gesetzt werden:

```text
DATAHORT_COOKIE_SECURE=true
DATAHORT_ALLOW_DEVELOPMENT_IDENTITY=false
```

TLS ist für Login, Callback und alle API-Zugriffe außerhalb lokaler Entwicklung
verpflichtend. Der öffentliche Reverse Proxy sollte zusätzlich Rate Limits für
`/auth/login`, `/auth/register` und `/connect` setzen.
