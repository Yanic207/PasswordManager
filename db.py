"""Verschlüsselte Passwort-Datenbank (SQLite + SQLCipher).

Ohne Master-Passwort ist ``vault.db`` nicht lesbar: SQLCipher verschlüsselt
jede Seite (AES-256) und authentifiziert sie (HMAC-SHA512).  Daneben liegt
``vault.json`` mit Salt und KDF-Parametern -- beides zusammen ergibt erst den
Schlüssel, das Passwort selbst wird nie gespeichert.

    python3 db.py init
    python3 db.py add URL USER PASSWORT [NOTIZ]
    python3 db.py list | search BEGRIFF | get ID
    python3 db.py update ID [--url U] [--username U] [--password P] [--note N]
    python3 db.py delete ID
    python3 db.py passwd
"""

import argparse
import base64
import json
import os
import sys
from getpass import getpass
from pathlib import Path

from argon2.low_level import Type, hash_secret_raw
from sqlcipher3 import dbapi2 as sqlite3

DB = Path(os.getenv("PASSWORD_DB") or Path(__file__).with_name("vault.db"))
META = DB.with_name("vault.json")

# Argon2id: 64 MiB, 3 Durchgänge -> ~50-100 ms pro Entsperren.
KDF = {"time_cost": 3, "memory_cost": 65536, "parallelism": 4}

SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    url        TEXT NOT NULL,
    username   TEXT NOT NULL,
    password   TEXT NOT NULL,
    note       TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_entries_url ON entries (url);
"""


def derive(password: str, salt: bytes, params: dict | None = None) -> bytes:
    """Master-Passwort + Salt -> 256-bit-Datenbankschlüssel."""
    return hash_secret_raw(
        password.encode("utf-8"),
        salt,
        hash_len=32,
        type=Type.ID,
        **(params or KDF),
    )


def load_meta() -> dict:
    if not META.exists():
        sys.exit(f"Kein Vault: {META}\nErst 'python3 db.py init' ausführen.")
    return json.loads(META.read_text(encoding="utf-8"))


def save_meta(salt: bytes) -> None:
    META.write_text(
        json.dumps({"salt": base64.b64encode(salt).decode("ascii"), **KDF}) + "\n",
        encoding="utf-8",
    )
    os.chmod(META, 0o600)


def connect(key: bytes) -> sqlite3.Connection:
    conn = sqlite3.connect(DB)
    # PRAGMA lässt sich nicht parametrisieren; der Wert ist Hex aus eigenen
    # Bytes.  x'...' = Rohschlüssel, SQLCipher wendet selbst keinen KDF an.
    conn.execute(f"PRAGMA key = \"x'{key.hex()}'\"")
    try:
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlite3.DatabaseError:
        sys.exit("Falsches Master-Passwort oder beschädigte Datenbank.")
    os.chmod(DB, 0o600)
    conn.row_factory = sqlite3.Row
    return conn


def unlock() -> sqlite3.Connection:
    meta = load_meta()
    params = {name: meta[name] for name in KDF}
    return connect(derive(getpass("Master-Passwort: "), base64.b64decode(meta["salt"]), params))


def ask_new_password() -> str:
    password = getpass("Neues Master-Passwort: ")
    if len(password) < 8 or getpass("Wiederholen: ") != password:
        sys.exit("Passwort zu kurz (min. 8) oder Eingaben verschieden.")
    return password


def show(rows: list) -> None:
    if not rows:
        print("Keine Einträge.")
    for r in rows:
        note = f"  ({r['note']})" if r["note"] else ""
        print(f"#{r['id']:<3} {r['url']} | {r['username']} | {r['password']}{note}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Passwort-Datenbank (SQLCipher)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="Vault und Datenbank anlegen")
    sub.add_parser("list", help="Alle Einträge anzeigen")
    sub.add_parser("passwd", help="Master-Passwort ändern")

    p = sub.add_parser("add", help="Eintrag hinzufügen")
    p.add_argument("url")
    p.add_argument("username")
    p.add_argument("password")
    p.add_argument("note", nargs="?", default=None)

    p = sub.add_parser("search", help="Einträge durchsuchen")
    p.add_argument("query")

    p = sub.add_parser("get", help="Einen Eintrag anzeigen")
    p.add_argument("id", type=int)

    p = sub.add_parser("update", help="Eintrag ändern")
    p.add_argument("id", type=int)
    for field in ("url", "username", "password", "note"):
        p.add_argument(f"--{field}")

    p = sub.add_parser("delete", help="Eintrag löschen")
    p.add_argument("id", type=int)

    args = parser.parse_args()

    if args.cmd == "init":
        if META.exists() or DB.exists():
            sys.exit("Vault existiert schon.")
        password = ask_new_password()
        salt = os.urandom(16)
        save_meta(salt)
        conn = connect(derive(password, salt))
        conn.executescript(SCHEMA)
        conn.commit()
        conn.close()
        print(f"Angelegt: {DB}")
        return

    conn = unlock()
    try:
        if args.cmd == "add":
            cur = conn.execute(
                "INSERT INTO entries (url, username, password, note) VALUES (?, ?, ?, ?)",
                (args.url, args.username, args.password, args.note),
            )
            conn.commit()
            print(f"Gespeichert als #{cur.lastrowid}")

        elif args.cmd == "list":
            show(list(conn.execute(
                "SELECT * FROM entries ORDER BY url COLLATE NOCASE, username"
            )))

        elif args.cmd == "search":
            like = f"%{args.query}%"
            show(list(conn.execute(
                "SELECT * FROM entries WHERE url LIKE ? OR username LIKE ? OR note LIKE ?"
                " ORDER BY url COLLATE NOCASE",
                (like, like, like),
            )))

        elif args.cmd == "get":
            rows = list(conn.execute("SELECT * FROM entries WHERE id = ?", (args.id,)))
            if not rows:
                sys.exit(f"Kein Eintrag mit id {args.id}.")
            show(rows)

        elif args.cmd == "update":
            fields = {f: getattr(args, f) for f in ("url", "username", "password", "note")
                      if getattr(args, f) is not None}
            if not fields:
                sys.exit("Nichts angegeben.")
            assignments = ", ".join(f"{name} = ?" for name in fields)
            conn.execute(
                f"UPDATE entries SET {assignments}, updated_at = datetime('now') WHERE id = ?",
                (*fields.values(), args.id),
            )
            conn.commit()
            print("Aktualisiert." if conn.total_changes else "Nichts geändert.")

        elif args.cmd == "delete":
            conn.execute("DELETE FROM entries WHERE id = ?", (args.id,))
            conn.commit()
            print("Gelöscht." if conn.total_changes else "Nichts gelöscht.")

        elif args.cmd == "passwd":
            password = ask_new_password()
            salt = os.urandom(16)
            # Erst die DB neu verschlüsseln, dann den neuen Salt ablegen --
            # danach passen Passwort und Datei wieder zusammen.
            conn.execute(f"PRAGMA rekey = \"x'{derive(password, salt).hex()}'\"")
            save_meta(salt)
            print("Master-Passwort geändert.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
