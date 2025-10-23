"""Output helpers for writing the updated password CSV."""
from __future__ import annotations

import csv
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .password_generator import PasswordEncryptor

LOGGER = logging.getLogger(__name__)

CSV_HEADER = ["Website", "Benutzername", "Passwort", "Zeitstempel", "Verschluesselung", "Metadaten"]


def append_record(
    output_path: Path,
    website: str,
    username: str,
    password: str,
    encryptor: Optional[PasswordEncryptor] = None,
) -> None:
    """Append a record to the output CSV, optionally encrypting the password."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    is_new_file = not output_path.exists()

    if encryptor:
        encrypted_password = encryptor.encrypt(password)
        encryption_label = "fernet"
        metadata = json.dumps(encryptor.metadata())
        stored_password = encrypted_password
    else:
        encryption_label = "plaintext"
        metadata = ""
        stored_password = password

    timestamp = datetime.now(timezone.utc).isoformat()
    LOGGER.debug("Schreibe Passwort-Eintrag für %s", website)

    with output_path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        if is_new_file:
            writer.writerow(CSV_HEADER)
        writer.writerow([website, username, stored_password, timestamp, encryption_label, metadata])
