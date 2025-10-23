"""Configuration helpers for the password reset automation."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, Optional

from dotenv import load_dotenv
from selenium.webdriver.common.by import By

LOGGER = logging.getLogger(__name__)

LEGACY_LOCATOR_KEYS = {
    "username_locator": "username_selector",
    "submit_locator": "submit_selector",
    "confirmation_locator": "confirmation_selector",
    "password_field_locator": "password_field_selector",
    "confirm_password_field_locator": "confirm_password_field_selector",
    "finalize_locator": "finalize_selector",
}


@dataclass
class Locator:
    """Representation of a Selenium locator loaded from configuration."""

    strategy: str
    value: str

    def to_selenium(self) -> tuple[str, str]:
        """Translate the configured strategy into a Selenium ``By`` tuple."""

        strategy_map = {
            "css": By.CSS_SELECTOR,
            "css_selector": By.CSS_SELECTOR,
            "xpath": By.XPATH,
            "id": By.ID,
            "name": By.NAME,
            "class": By.CLASS_NAME,
            "class_name": By.CLASS_NAME,
            "tag": By.TAG_NAME,
            "tag_name": By.TAG_NAME,
            "link_text": By.LINK_TEXT,
            "partial_link_text": By.PARTIAL_LINK_TEXT,
        }
        normalized = self.strategy.strip().lower().replace("-", "_")
        try:
            by = strategy_map[normalized]
        except KeyError as exc:
            raise ValueError(f"Unbekannte Locator-Strategie: {self.strategy}") from exc
        return by, self.value


@dataclass
class SiteConfig:
    """Configuration for automating a single website."""

    website: str
    forgot_password_url: str
    username_locator: Locator
    submit_locator: Locator
    confirmation_locator: Optional[Locator] = None
    confirmation_text: Optional[str] = None
    email_subject_keywords: Optional[list[str]] = None
    email_link_pattern: Optional[str] = None
    password_field_locator: Optional[Locator] = None
    confirm_password_field_locator: Optional[Locator] = None
    finalize_locator: Optional[Locator] = None


def ensure_env_loaded(env_path: Optional[os.PathLike[str]] = None) -> None:
    """Load environment variables from a ``.env`` file if available."""

    if env_path is None:
        env_path = Path.cwd() / ".env"

    if Path(env_path).exists():
        load_dotenv(env_path)
        LOGGER.debug("Loaded environment variables from %s", env_path)
    else:
        LOGGER.debug("No .env file found at %s; skipping load", env_path)


def load_site_config(config_path: os.PathLike[str]) -> Dict[str, SiteConfig]:
    """Load the selector configuration for each website."""

    config_file = Path(config_path)
    if not config_file.exists():
        raise FileNotFoundError(f"Konfigurationsdatei nicht gefunden: {config_file}")

    with config_file.open("r", encoding="utf-8") as fh:
        try:
            raw_config = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Ungültiges JSON in {config_file}: {exc}") from exc

    if not isinstance(raw_config, dict):
        raise ValueError("Erwartet ein JSON-Objekt auf oberster Ebene für Konfiguration")

    processed: Dict[str, SiteConfig] = {}
    for website, cfg in raw_config.items():
        try:
            processed[website] = SiteConfig(
                website=website,
                forgot_password_url=_expect_string(cfg, "forgot_password_url", website),
                username_locator=_parse_locator(cfg, "username_locator", website),
                submit_locator=_parse_locator(cfg, "submit_locator", website),
                confirmation_locator=_parse_optional_locator(cfg, "confirmation_locator", website),
                confirmation_text=_expect_optional_string(cfg, "confirmation_text", website),
                email_subject_keywords=_parse_subject_keywords(cfg.get("email_subject_keywords")),
                email_link_pattern=_expect_optional_string(cfg, "email_link_pattern", website),
                password_field_locator=_parse_optional_locator(cfg, "password_field_locator", website),
                confirm_password_field_locator=_parse_optional_locator(
                    cfg, "confirm_password_field_locator", website
                ),
                finalize_locator=_parse_optional_locator(cfg, "finalize_locator", website),
            )
        except KeyError as exc:
            raise ValueError(
                f"Konfiguration für '{website}' ist unvollständig. Fehlender Schlüssel: {exc}"
            ) from exc

    return processed


def get_email_credentials() -> dict[str, str | int | bool]:
    """Retrieve email credentials from environment variables.

    The credentials are not persisted in code; they must be supplied at runtime via
    environment variables (possibly loaded from a .env file).
    """

    required_keys = ["EMAIL_SERVER", "EMAIL_USERNAME", "EMAIL_PORT"]
    missing = [key for key in required_keys if not os.getenv(key)]
    if missing:
        raise EnvironmentError(
            "Fehlende E-Mail-Konfigurationswerte in den Umgebungsvariablen: "
            + ", ".join(missing)
        )

    credentials: dict[str, str | int | bool] = {
        "server": os.environ["EMAIL_SERVER"],
        "username": os.environ["EMAIL_USERNAME"],
        "port": int(os.environ["EMAIL_PORT"]),
        "use_ssl": os.getenv("EMAIL_USE_SSL", "true").lower() in {"1", "true", "yes"},
    }

    if folder := os.getenv("EMAIL_FOLDER"):
        credentials["folder"] = folder
    if poll := os.getenv("EMAIL_POLL_INTERVAL"):
        credentials["poll_interval"] = int(poll)
    if timeout := os.getenv("EMAIL_TIMEOUT"):
        credentials["timeout"] = int(timeout)

    return credentials


def _parse_locator(config: dict, key: str, website: str) -> Locator:
    if key not in config:
        legacy = LEGACY_LOCATOR_KEYS.get(key)
        if legacy and legacy in config:
            LOGGER.warning(
                "Konfigurationsschlüssel '%s' ist veraltet. Bitte auf '%s' aktualisieren (Website '%s').",
                legacy,
                key,
                website,
            )
            value = config[legacy]
        else:
            raise ValueError(f"Konfigurationsschlüssel '{key}' fehlt für Website '{website}'")
    else:
        value = config[key]

    locator = _coerce_locator(value, key, website)
    if locator is None:
        raise ValueError(f"'{key}' darf nicht leer sein für Website '{website}'")
    return locator


def _parse_optional_locator(config: dict, key: str, website: str) -> Optional[Locator]:
    if key not in config:
        legacy = LEGACY_LOCATOR_KEYS.get(key)
        if not legacy or legacy not in config:
            return None
        LOGGER.warning(
            "Konfigurationsschlüssel '%s' ist veraltet. Bitte auf '%s' aktualisieren (Website '%s').",
            legacy,
            key,
            website,
        )
        value = config[legacy]
    else:
        value = config[key]
    return _coerce_locator(value, key, website)


def _coerce_locator(value, key: str, website: str) -> Optional[Locator]:
    if value in {None, ""}:
        return None
    if isinstance(value, str):
        return Locator("css", value)
    if isinstance(value, dict):
        strategy = value.get("strategy") or value.get("by")
        locator_value = value.get("value")
        if not strategy or not locator_value:
            raise ValueError(
                f"Ungültiger Locator für '{key}' in Website '{website}'. Erwartet Felder 'strategy' und 'value'."
            )
        return Locator(strategy=strategy, value=locator_value)
    raise ValueError(
        f"Locator für '{key}' in Website '{website}' muss entweder String oder Objekt mit 'strategy'/'value' sein"
    )


def _expect_string(config: dict, key: str, website: str) -> str:
    try:
        value = config[key]
    except KeyError as exc:
        raise exc
    if not isinstance(value, str) or not value:
        raise ValueError(
            f"Konfiguration '{key}' für Website '{website}' muss ein nicht-leerer String sein"
        )
    return value


def _expect_optional_string(config: dict, key: str, website: str) -> Optional[str]:
    if key not in config:
        return None
    value = config[key]
    if value in {None, ""}:
        return None
    if not isinstance(value, str):
        raise ValueError(
            f"Konfiguration '{key}' für Website '{website}' muss ein String sein, falls vorhanden"
        )
    return value


def _parse_subject_keywords(value: Optional[object]) -> Optional[list[str]]:
    if value in {None, ""}:
        return None
    if isinstance(value, str):
        return [value]
    if isinstance(value, Iterable):
        keywords: list[str] = []
        for item in value:
            if not isinstance(item, str) or not item.strip():
                raise ValueError(
                    "Alle Einträge in 'email_subject_keywords' müssen nicht-leere Strings sein"
                )
            keywords.append(item.strip())
        return keywords if keywords else None
    raise ValueError("'email_subject_keywords' muss String oder Liste von Strings sein")
