import os 

from argon2.low_level import hash_secret_raw, Type
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


ARGON2_TIME_COST = 3
ARGON2_MEMORY_COST = 65536
ARGON2_PARALLELISM = 4
KEY_LENGTH = 32

SALT_LENGTH = 16
NONCE_LENGTH = 12


def derive_key(master_password: str, salt: bytes) -> bytes:
    """Derive a 265-bit encryption key form the master password."""

    return hash_secret_raw(
        secret=master_password.encode("utf-8"),
        salt=salt,
        time_cost=ARGON2_TIME_COST,
        memory_cost=ARGON2_MEMORY_COST,
        parallelism=ARGON2_PARALLELISM,
        hash_len=KEY_LENGTH,
        type=Type.ID,
    )


def encrypt_key(database_key: bytes, wrapping_key: bytes) -> tuple[bytes, bytes]:
    """Encrypt the database key using AES-256-GCM."""

    nonce = os.urandom(NONCE_LENGTH)

    aes = AESGCM(wrapping_key)
    encrypted_key = aes.encrypt(nonce, database_key, None)

    return nonce, encrypted_key


def decrypt_key(
    nonce: bytes,
    encrypted_key: bytes,
    wrapping_key: bytes,
) -> bytes:
    """Decrypt and authenticate the database key."""

    aes = AESGCM(wrapping_key)

    return aes.decrypt(nonce, encrypted_key, None)


def generate_database_key() -> bytes:
    """Generate a cryptographically secure 256-bit database key."""

    return os.urandom(KEY_LENGTH)


def generate_salt() -> bytes:
    """Generate a random salt for Argon2id."""

    return os.urandom(SALT_LENGTH)