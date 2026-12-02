# PasswordManager

Verschlüsselte Passwort-Datenbank: SQLite-Datei, verschlüsselt mit SQLCipher
(AES-256) und HMAC-authentifiziert. Ohne Master-Passwort ist die Datei nicht
lesbar.

## Wie es funktioniert

- `vault.db` – verschlüsselte Datenbank (Tabelle `entries`)
- `vault.json` – Salt + Argon2id-Parameter (kein Passwort, kein Schlüssel)

Der Schlüssel ist `Argon2id(master_passwort, salt)` (64 MiB, 3 Durchgänge) und
wird SQLCipher als Rohschlüssel übergeben. Falsches Passwort → HMAC-Prüfung
schlägt fehl, die Datenbank lässt sich nicht öffnen.

## Installation

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Benutzung

```bash
.venv/bin/python db.py init                     # Vault + DB anlegen
.venv/bin/python db.py add https://example.com alice geheim "Notiz"
.venv/bin/python db.py list
.venv/bin/python db.py search example
.venv/bin/python db.py get 1
.venv/bin/python db.py update 1 --note "neu"
.venv/bin/python db.py delete 1
.venv/bin/python db.py passwd                   # Master-Passwort ändern
```

`db.py` fragt das Master-Passwort jeweils per Eingabe ab.

## Hinweise

- Passwort vergessen = Daten weg. Es gibt keinen Recovery-Pfad.
- `vault.db` und `vault.json` liegen beide im Projektordner; einstellbar über
  `PASSWORD_DB` (der Salt landet daneben).
- Beide Dateien nicht einchecken (siehe `.gitignore`).
