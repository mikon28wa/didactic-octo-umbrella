"""Utilities for polling confirmation e-mails via IMAP."""
from __future__ import annotations

import imaplib
import logging
import re
import time
from dataclasses import dataclass
from email import message_from_bytes
from email.message import Message
from getpass import getpass
from typing import Iterable, Optional

LOGGER = logging.getLogger(__name__)


@dataclass
class EmailConfig:
    server: str
    username: str
    port: int
    use_ssl: bool = True
    folder: str = "INBOX"
    poll_interval: int = 15
    timeout: int = 300


class EmailClient:
    """Context manager that handles IMAP connectivity."""

    def __init__(self, config: EmailConfig, password: Optional[str] = None) -> None:
        self.config = config
        self.password = password
        self._connection: Optional[imaplib.IMAP4] = None

    def __enter__(self) -> "EmailClient":
        LOGGER.debug(
            "Connecting to IMAP server %s:%s (ssl=%s)",
            self.config.server,
            self.config.port,
            self.config.use_ssl,
        )
        if self.config.use_ssl:
            self._connection = imaplib.IMAP4_SSL(self.config.server, self.config.port)
        else:
            self._connection = imaplib.IMAP4(self.config.server, self.config.port)

        password = self.password or getpass("E-Mail Passwort: ")
        self._connection.login(self.config.username, password)
        LOGGER.debug("Logged into IMAP server as %s", self.config.username)
        self._connection.select(self.config.folder)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._connection is not None:
            try:
                self._connection.logout()
            except imaplib.IMAP4.error:
                LOGGER.exception("Fehler beim Logout vom IMAP-Server")
            finally:
                self._connection = None

    def wait_for_confirmation_link(
        self,
        subject_keywords: Iterable[str],
        link_pattern: str,
    ) -> Optional[str]:
        """Poll the mailbox until an email containing the confirmation link arrives."""

        deadline = time.time() + self.config.timeout
        compiled_pattern = re.compile(link_pattern)
        keywords = [kw.lower() for kw in subject_keywords]

        while time.time() < deadline:
            link = self._poll_mailbox(keywords, compiled_pattern)
            if link:
                return link
            LOGGER.debug(
                "Keine passende E-Mail gefunden. Warte %ss und versuche es erneut...",
                self.config.poll_interval,
            )
            time.sleep(self.config.poll_interval)

        LOGGER.error("Timeout: Keine Bestätigungs-E-Mail eingetroffen")
        return None

    def _poll_mailbox(self, keywords: list[str], pattern: re.Pattern[str]) -> Optional[str]:
        if self._connection is None:
            raise RuntimeError("IMAP-Verbindung ist nicht initialisiert")

        status, message_numbers = self._connection.search(None, "UNSEEN")
        if status != "OK":
            LOGGER.error("Fehler beim Durchsuchen der Mailbox: %s", status)
            return None

        for num in message_numbers[0].split():
            status, data = self._connection.fetch(num, "(RFC822)")
            if status != "OK" or not data:
                LOGGER.warning("Konnte Nachricht %s nicht abrufen", num)
                continue

            message_bytes = data[0][1]
            message = message_from_bytes(message_bytes)
            if self._matches_keywords(message, keywords):
                LOGGER.info("Bestätigungs-E-Mail gefunden: %s", message.get("Subject", "<ohne Betreff>"))
                link = self._extract_link(message, pattern)
                if link:
                    return link

        return None

    @staticmethod
    def _matches_keywords(message: Message, keywords: list[str]) -> bool:
        subject = (message.get("Subject") or "").lower()
        return all(keyword in subject for keyword in keywords)

    @staticmethod
    def _extract_link(message: Message, pattern: re.Pattern[str]) -> Optional[str]:
        if message.is_multipart():
            for part in message.walk():
                if part.get_content_type() in {"text/plain", "text/html"}:
                    payload = part.get_payload(decode=True)
                    if payload:
                        text = payload.decode(part.get_content_charset() or "utf-8", errors="ignore")
                        if match := pattern.search(text):
                            return match.group(0)
        else:
            payload = message.get_payload(decode=True)
            if payload:
                text = payload.decode(message.get_content_charset() or "utf-8", errors="ignore")
                if match := pattern.search(text):
                    return match.group(0)
        return None
