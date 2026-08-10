# Admin-Dashboard

Das serverseitig gerenderte Dashboard ist unter `/admin` erreichbar. Es nutzt
Jinja2-Templates, semantisches HTML und Pico CSS vom jsDelivr-CDN. Es benötigt
kein JavaScript und keinen separaten Frontend-Build.

## Ersten Admin festlegen

Admins werden explizit über die Konfiguration gebootstrapped:

```text
DATAHORT_ADMIN_USERS=jonas
```

Mehrere Benutzernamen werden durch Kommas getrennt. Ein dort eingetragener
Benutzer besitzt beim nächsten Login Adminzugriff. Neu registrierte Benutzer
erhalten die Rolle zusätzlich dauerhaft in der Datenbank.

Anschließend anmelden und öffnen:

```text
http://127.0.0.1:8000/auth/login?next_path=/admin
```

## Funktionen

- Übersicht über Benutzer, Apps, Records, Dateien, Speicher und Sitzungen
- Benutzer anzeigen, sperren, wieder aktivieren und mitsamt ihren Daten löschen
- Adminrolle und Speicherverbrauch eines Benutzers anzeigen
- Sitzungen eines Benutzers widerrufen
- Apps, Collections, Recordzahlen und Speicherverbrauch anzeigen
- Gesamtspeicherlimit direkt bei der jeweiligen App bearbeiten
- Origins mit jeweils eigenen DB- und Files-Rechten hinzufügen, bearbeiten und entfernen
- Freigaben widerrufen, wieder aktivieren oder dauerhaft löschen: Widerrufen
  behält den Verlauf und kann rückgängig gemacht werden; Löschen entfernt
  Freigabe, Tokens und Origin-Regeln, aber nicht die App-Daten
- Sicherheitsstatus für Cookies, Debug-Identität, CORS und öffentliche Grants

App- oder Benutzerlöschung und automatische Speicherbereinigung sind bewusst
nicht enthalten. Diese destruktiven Funktionen sollen erst nach separater
Prüfung ergänzt werden.

## Formularschutz

Alle schreibenden Adminformulare verwenden ein sitzungsgebundenes CSRF-Token.
Session- und CSRF-Cookies werden beim Login gemeinsam erzeugt und beim Logout
gelöscht. Für einen öffentlichen Server muss weiterhin gelten:

```text
DATAHORT_COOKIE_SECURE=true
DATAHORT_ALLOW_DEVELOPMENT_IDENTITY=false
```
