"""Password generation and optional encryption utilities.

This module exposes both the modern :class:`PasswordEncryptor` abstraction and
lightweight helper functions compatible with the earlier prototype shared via
`grok.com`.  By keeping both APIs in sync we can freely re-use helper scripts
that expect ``generate_strong_password`` / ``encrypt_password`` style helpers
while still offering the richer metadata-aware interface used by the rest of
this project.
"""
from __future__ import annotations

import base64
import binascii
import logging
import os
import secrets
import string
from dataclasses import dataclass
from typing import Any, Mapping, Optional

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

LOGGER = logging.getLogger(__name__)

DEFAULT_ALPHABET = string.ascii_letters + string.digits + "!@#$%^&*()-_=+[]{};:,.?"
DEFAULT_PASSWORD_LENGTH = 24
DEFAULT_ITERATIONS = 390_000


def generate_password(
    length: int = DEFAULT_PASSWORD_LENGTH, alphabet: str = DEFAULT_ALPHABET
) -> str:
    """Generate a secure random password."""

    if length < 12:
        raise ValueError("Passwortlänge sollte mindestens 12 Zeichen betragen")
    password = "".join(secrets.choice(alphabet) for _ in range(length))
    LOGGER.debug("Generiertes Passwort mit Länge %s", length)
    return password


def generate_strong_password(length: int = DEFAULT_PASSWORD_LENGTH) -> str:
    """Backward compatible wrapper returning a random password.

    The helper mirrors the version produced in the alternative prototype so
    existing tooling can keep calling it unchanged.  Internally it simply
    delegates to :func:`generate_password` to benefit from any future
    enhancements (custom alphabet, minimum length validation, logging, ...).
    """

    return generate_password(length=length)


@dataclass
class PasswordEncryptor:
    """Encrypt and decrypt passwords using Fernet with PBKDF2-derived keys."""

    master_password: str
    salt: bytes
    iterations: int = DEFAULT_ITERATIONS

    def __post_init__(self) -> None:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=self.salt,
            iterations=self.iterations,
        )
        key = base64.urlsafe_b64encode(kdf.derive(self.master_password.encode("utf-8")))
        self._fernet = Fernet(key)
        LOGGER.debug("PasswordEncryptor initialisiert (Salt=%s, Iterationen=%s)", self.salt.hex(), self.iterations)

    def encrypt(self, value: str) -> str:
        LOGGER.debug("Passwort wird verschlüsselt")
        return self._fernet.encrypt(value.encode("utf-8")).decode("utf-8")

    def decrypt(self, token: str) -> str:
        LOGGER.debug("Passwort wird entschlüsselt")
        try:
            return self._fernet.decrypt(token.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            LOGGER.debug("Ungültiges Token oder falsches Master-Passwort", exc_info=exc)
            raise ValueError("Ungültiges Token oder falsches Master-Passwort.") from exc

    def metadata(self) -> dict[str, str | int]:
        return {
            "salt": base64.b64encode(self.salt).decode("ascii"),
            "iterations": self.iterations,
            "kdf": "PBKDF2HMAC-SHA256",
        }

    @classmethod
    def from_metadata(
        cls, master_password: str, metadata: Mapping[str, Any]
    ) -> "PasswordEncryptor":
        """Rebuild an encryptor using stored metadata from the CSV output."""

        try:
            salt_encoded = metadata["salt"]
        except KeyError as exc:
            raise ValueError("Metadaten enthalten keinen Salt-Wert.") from exc

        if not isinstance(salt_encoded, str):
            raise ValueError("Salt-Metadaten müssen als Base64-kodierte Zeichenkette vorliegen.")

        try:
            salt = base64.b64decode(salt_encoded)
        except binascii.Error as exc:
            raise ValueError("Salt konnte nicht aus Base64 dekodiert werden.") from exc

        iterations_value = metadata.get("iterations", DEFAULT_ITERATIONS)
        try:
            iterations = int(iterations_value)
        except (TypeError, ValueError) as exc:
            raise ValueError("Iterationswert in den Metadaten ist ungültig.") from exc

        return cls(master_password=master_password, salt=salt, iterations=iterations)


def create_encryptor(
    master_password: str,
    salt: Optional[bytes | str] = None,
    *,
    iterations: int = DEFAULT_ITERATIONS,
) -> PasswordEncryptor:
    """Factory to create an encryptor with optional custom salt and iterations."""

    if salt is None:
        salt_bytes = os.urandom(16)
    elif isinstance(salt, bytes):
        salt_bytes = salt
    elif isinstance(salt, str):
        try:
            salt_bytes = base64.b64decode(salt)
        except binascii.Error as exc:
            raise ValueError("Ungültiger Salt: Erwartet Base64-kodierten Wert.") from exc
    else:
        raise TypeError("Salt muss entweder Bytes oder eine Base64-kodierte Zeichenkette sein.")

    if iterations <= 0:
        raise ValueError("Iterationswert muss positiv sein.")

    return PasswordEncryptor(master_password=master_password, salt=salt_bytes, iterations=iterations)


def encrypt_password(
    password: str,
    master_pw: str,
    salt: Optional[bytes] = None,
    *,
    iterations: int = DEFAULT_ITERATIONS,
) -> tuple[str, bytes]:
    """Compatibility helper matching the prototype encryptor signature."""

    encryptor = create_encryptor(master_pw, salt=salt, iterations=iterations)
    encrypted = encryptor.encrypt(password)
    return encrypted, encryptor.salt


def decrypt_password(
    encrypted: str,
    master_pw: str,
    salt: bytes,
    *,
    iterations: int = DEFAULT_ITERATIONS,
) -> str:
    """Compatibility helper matching the prototype decryptor signature."""

    encryptor = create_encryptor(master_pw, salt=salt, iterations=iterations)
    return encryptor.decrypt(encrypted)
