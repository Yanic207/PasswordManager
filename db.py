"""Kleine SQLite-Datenbank für Zugangsdaten (url, username, password, note).

Nur Standardbibliothek, keine Abhängigkeiten.

CLI:
    python3 db.py init
    python3 db.py add https://example.com alice geheim "Mein Kommentar"
    python3 db.py list
    python3 db.py search example
    python3 db.py get 1
    python3 db.py update 1 --note "neuer Kommentar"
    python3 db.py delete 1
"""

from __future__ import annotations

import argparse
from getpass import getpass
import os
from sqlcipher3 import dbapi2 as sqlite3
import sys
from pathlib import Path
from typing import Any
from vault import create_vault, unlock_vault

DB_PATH = Path(
    os.getenv("PASSWORD_DB", Path(__file__).with_name("passwords.encrypted.db"))
)
SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def connect(
    database_key: bytes,
    db_path: Path | str = DB_PATH,
) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)

    conn.execute(f"PRAGMA key = \"x'{database_key.hex()}'\"")

    conn.execute("SELECT count(*) FROM sqlite_master").fetchone()

    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()


def add_entry(
    conn: sqlite3.Connection,
    url: str,
    username: str,
    password: str,
    note: str | None = None,
) -> int:
    cur = conn.execute(
        "INSERT INTO entries (url, username, password, note) VALUES (?, ?, ?, ?)",
        (url, username, password, note),
    )
    conn.commit()
    return int(cur.lastrowid)


def list_entries(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM entries ORDER BY url COLLATE NOCASE, username"))


def get_entry(conn: sqlite3.Connection, entry_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()


def search_entries(conn: sqlite3.Connection, query: str) -> list[sqlite3.Row]:
    like = f"%{query}%"
    return list(
        conn.execute(
            "SELECT * FROM entries"
            " WHERE url LIKE ? OR username LIKE ? OR note LIKE ?"
            " ORDER BY url COLLATE NOCASE",
            (like, like, like),
        )
    )


def update_entry(conn: sqlite3.Connection, entry_id: int, **fields: Any) -> bool:
    allowed = {"url", "username", "password", "note"}
    updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not updates:
        return False
    assignments = ", ".join(f"{k} = ?" for k in updates)
    params = [*updates.values(), entry_id]
    cur = conn.execute(
        f"UPDATE entries SET {assignments}, updated_at = datetime('now') WHERE id = ?",
        params,
    )
    conn.commit()
    return cur.rowcount > 0


def delete_entry(conn: sqlite3.Connection, entry_id: int) -> bool:
    cur = conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
    conn.commit()
    return cur.rowcount > 0


def _print_rows(rows: list[sqlite3.Row]) -> None:
    if not rows:
        print("Keine Einträge gefunden.")
        return
    for r in rows:
        note = f"  ({r['note']})" if r["note"] else ""
        print(f"#{r['id']:<3} {r['url']} | {r['username']} | {r['password']}{note}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Passwort-Datenbank (SQLite)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Tabelle anlegen")

    p_add = sub.add_parser("add", help="Eintrag hinzufügen")
    p_add.add_argument("url")
    p_add.add_argument("username")
    p_add.add_argument("password")
    p_add.add_argument("note", nargs="?", default=None)

    sub.add_parser("list", help="Alle Einträge anzeigen")

    p_search = sub.add_parser("search", help="Einträge durchsuchen")
    p_search.add_argument("query")

    p_get = sub.add_parser("get", help="Einen Eintrag anzeigen")
    p_get.add_argument("id", type=int)

    p_upd = sub.add_parser("update", help="Eintrag ändern")
    p_upd.add_argument("id", type=int)
    p_upd.add_argument("--url")
    p_upd.add_argument("--username")
    p_upd.add_argument("--password")
    p_upd.add_argument("--note")

    p_del = sub.add_parser("delete", help="Eintrag löschen")
    p_del.add_argument("id", type=int)

    args = parser.parse_args(argv)

    with connect() as conn:
        init_db(conn)

        if args.command == "init":
            print(f"Datenbank bereit: {DB_PATH}")
        elif args.command == "add":
            entry_id = add_entry(conn, args.url, args.username, args.password, args.note)
            print(f"Gespeichert als #{entry_id}")
        elif args.command == "list":
            _print_rows(list_entries(conn))
        elif args.command == "search":
            _print_rows(search_entries(conn, args.query))
        elif args.command == "get":
            row = get_entry(conn, args.id)
            if row is None:
                print(f"Kein Eintrag mit id {args.id}.", file=sys.stderr)
                return 1
            _print_rows([row])
        elif args.command == "update":
            ok = update_entry(
                conn,
                args.id,
                url=args.url,
                username=args.username,
                password=args.password,
                note=args.note,
            )
            print("Aktualisiert." if ok else "Nichts geändert.")
            return 0 if ok else 1
        elif args.command == "delete":
            ok = delete_entry(conn, args.id)
            print("Gelöscht." if ok else "Nichts gelöscht.")
            return 0 if ok else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
