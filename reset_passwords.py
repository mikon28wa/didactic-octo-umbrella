"""CLI script to automate password reset workflows across multiple websites."""
from __future__ import annotations

import argparse
import csv
import logging
import sys
from getpass import getpass
from pathlib import Path
from typing import Iterable, Tuple

from tqdm import tqdm

from password_reset.config import ensure_env_loaded, get_email_credentials, load_site_config
from password_reset.email_client import EmailClient, EmailConfig
from password_reset.output import append_record
from password_reset.password_generator import create_encryptor, generate_password
from password_reset.web_automation import WebAutomator

LOGGER = logging.getLogger(__name__)
REQUIRED_COLUMNS = {"Website", "Benutzername", "Passwort"}


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Automatisiertes Passwort-Reset-Skript")
    parser.add_argument("--input", default="passwörter_alt.csv", help="Pfad zur Eingabedatei")
    parser.add_argument("--config", default="config.json", help="Pfad zur Selektorkonfiguration")
    parser.add_argument("--output", default="passwörter_neu.csv", help="Pfad zur Ausgabedatei")
    parser.add_argument("--log-file", default="logs/password_reset.log", help="Pfad zur Log-Datei")
    parser.add_argument("--env", default=None, help="Optionaler Pfad zu einer .env-Datei")
    parser.add_argument("--password-length", type=int, default=24, help="Länge des neuen Passworts")
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Browser sichtbar starten (nicht headless)",
    )
    parser.add_argument(
        "--encrypt",
        action="store_true",
        help="Neue Passwörter verschlüsselt speichern",
    )
    return parser.parse_args(argv)


def setup_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    logging.basicConfig(level=logging.DEBUG, handlers=[file_handler, console_handler])


def read_input_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"Eingabedatei nicht gefunden: {path}")

    with path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None or not REQUIRED_COLUMNS.issubset(reader.fieldnames):
            raise ValueError(
                "CSV-Datei muss die Spalten 'Website', 'Benutzername' und 'Passwort' enthalten"
            )
        rows = [row for row in reader]

    LOGGER.debug("%s Einträge aus CSV geladen", len(rows))
    return rows


def build_email_config() -> Tuple[EmailConfig, str]:
    credentials = get_email_credentials()
    password = getpass("E-Mail Passwort: ")
    config = EmailConfig(
        server=str(credentials["server"]),
        username=str(credentials["username"]),
        port=int(credentials["port"]),
        use_ssl=bool(credentials["use_ssl"]),
        folder=str(credentials.get("folder", "INBOX")),
        poll_interval=int(credentials.get("poll_interval", 15)),
        timeout=int(credentials.get("timeout", 300)),
    )
    return config, password


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)

    ensure_env_loaded(args.env)
    setup_logging(Path(args.log_file))

    try:
        site_configs = load_site_config(args.config)
        entries = read_input_csv(Path(args.input))
    except Exception as exc:
        LOGGER.exception("Initialisierungsfehler: %s", exc)
        return 1

    email_config, email_password = build_email_config()

    encryptor = None
    if args.encrypt:
        LOGGER.info("Verschlüsselungsmodus aktiviert. Passwörter werden verschlüsselt gespeichert.")
        master_password = getpass("Master-Passwort für Verschlüsselung: ")
        encryptor = create_encryptor(master_password)
    else:
        LOGGER.warning("Passwörter werden im Klartext gespeichert. Nutzen Sie diese Option nur zu Testzwecken!")

    output_path = Path(args.output)

    headless = not args.no_headless

    with EmailClient(email_config, password=email_password) as email_client:
        with WebAutomator(headless=headless) as automator:
            for row in tqdm(entries, desc="Passwörter aktualisieren", unit="Website"):
                website = row.get("Website", "").strip()
                username = row.get("Benutzername", "").strip()

                if not website or not username:
                    LOGGER.error("Ungültiger Datensatz: %s", row)
                    continue

                site_config = site_configs.get(website)
                if not site_config:
                    LOGGER.error("Keine Konfiguration für Website '%s' gefunden", website)
                    continue

                try:
                    automator.submit_forgot_password(site_config, username)
                    subject_keywords = site_config.email_subject_keywords or [website]
                    link_pattern = site_config.email_link_pattern or r"https?://\S+"
                    confirmation_link = email_client.wait_for_confirmation_link(
                        subject_keywords, link_pattern
                    )
                    if not confirmation_link:
                        LOGGER.error("Bestätigungslink für %s konnte nicht ermittelt werden", website)
                        continue

                    automator.open_url(confirmation_link)
                    new_password = generate_password(args.password_length)
                    automator.set_new_password(site_config, new_password)
                    append_record(output_path, website, username, new_password, encryptor)
                    LOGGER.info("Passwort für %s erfolgreich aktualisiert", website)
                except Exception as exc:
                    LOGGER.exception("Fehler bei Verarbeitung von %s: %s", website, exc)
                    continue

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
