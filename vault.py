"""Verwaltung des verschlüsselt gespeicherten SQLCipher-Datenbankschlüssels."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag

from crypto import (
    KEY_LENGTH,
    NONCE_LENGTH,
    SALT_LENGTH,
    decrypt_key,
    derive_key,
    encrypt_key,
    generate_database_key,
    generate_salt,
)


VAULT_VERSION = 1
DEFAULT_VAULT_PATH = Path(__file__).with_name("vault.json")


def create_vault(
    master_password: str,
    vault_path: Path | str = DEFAULT_VAULT_PATH,
) -> bytes:
    """Create a vault and return the newly generated database key.

    The database key is stored only in encrypted form.  The master password is
    never written to disk.
    """
    if not master_password:
        raise ValueError("Master password cannot be empty.")

    path = Path(vault_path)
    salt = generate_salt()
    database_key = generate_database_key()
    wrapping_key = derive_key(master_password, salt)
    nonce, encrypted_key = encrypt_key(database_key, wrapping_key)

    metadata = {
        "version": VAULT_VERSION,
        "salt": _encode(salt),
        "nonce": _encode(nonce),
        "encrypted_key": _encode(encrypted_key),
    }

    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise FileExistsError(f"Vault already exists: {path}") from None

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(metadata, file, indent=2)
            file.write("\n")
    except Exception:
        path.unlink(missing_ok=True)
        raise

    return database_key


def unlock_vault(
    master_password: str,
    vault_path: Path | str = DEFAULT_VAULT_PATH,
) -> bytes:
    """Unlock a vault and return its SQLCipher database key."""
    if not master_password:
        raise ValueError("Master password cannot be empty.")

    path = Path(vault_path)
    try:
        with path.open(encoding="utf-8") as file:
            metadata = json.load(file)
    except FileNotFoundError:
        raise FileNotFoundError(f"Vault does not exist: {path}") from None
    except json.JSONDecodeError as error:
        raise ValueError("Vault metadata is invalid.") from error

    salt, nonce, encrypted_key = _validate_metadata(metadata)
    wrapping_key = derive_key(master_password, salt)

    try:
        database_key = decrypt_key(nonce, encrypted_key, wrapping_key)
    except InvalidTag:
        raise ValueError("Incorrect master password or corrupted vault.") from None

    if len(database_key) != KEY_LENGTH:
        raise ValueError("Vault contains an invalid database key.")

    return database_key


def _encode(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def _validate_metadata(metadata: Any) -> tuple[bytes, bytes, bytes]:
    if not isinstance(metadata, dict) or metadata.get("version") != VAULT_VERSION:
        raise ValueError("Unsupported or invalid vault metadata.")

    salt = _decode(metadata, "salt")
    nonce = _decode(metadata, "nonce")
    encrypted_key = _decode(metadata, "encrypted_key")

    if len(salt) != SALT_LENGTH or len(nonce) != NONCE_LENGTH:
        raise ValueError("Vault contains invalid cryptographic parameters.")
    if len(encrypted_key) != KEY_LENGTH + 16:
        raise ValueError("Vault contains an invalid encrypted database key.")

    return salt, nonce, encrypted_key


def _decode(metadata: dict[str, Any], field: str) -> bytes:
    value = metadata.get(field)
    if not isinstance(value, str):
        raise ValueError("Vault metadata is invalid.")
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, UnicodeEncodeError):
        raise ValueError("Vault metadata is invalid.") from None
