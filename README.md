# PasswordManager

Kleine SQLite-Datenbank für Zugangsdaten mit den Feldern `url`, `username`,
`password` und `note`. Nur Python-Standardbibliothek, keine Installation nötig.

## Schema

`schema.sql` legt die Tabelle `entries` an:

| Spalte       | Typ     | Bedeutung                      |
| ------------ | ------- | ------------------------------ |
| `id`         | INTEGER | Primärschlüssel (autoincrement) |
| `url`        | TEXT    | Webseite / Dienst (NOT NULL)    |
| `username`   | TEXT    | Benutzername (NOT NULL)         |
| `password`   | TEXT    | Passwort (NOT NULL)             |
| `note`       | TEXT    | Freitext-Notiz (optional)       |
| `created_at` | TEXT    | Zeitstempel beim Anlegen        |
| `updated_at` | TEXT    | Zeitstempel beim Ändern         |

## Benutzung

```bash
python3 db.py init
python3 db.py add https://example.com alice geheim "Mein Kommentar"
python3 db.py list
python3 db.py search example
python3 db.py get 1
python3 db.py update 1 --note "neuer Kommentar"
python3 db.py delete 1
```

Die Datenbankdatei ist standardmäßig `passwords.db` und kann über die
Umgebungsvariable `PASSWORD_DB` umgelenkt werden.

## Hinweis

Die Passwörter liegen aktuell im Klartext in `passwords.db`. Für den echten
Einsatz sollte die Datei verschlüsselt werden (z. B. SQLCipher) oder die
Passwörter zusätzlich verschlüsselt gespeichert werden.
