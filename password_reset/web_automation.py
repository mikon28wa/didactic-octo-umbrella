"""Helpers for automating browser interactions with Selenium."""
from __future__ import annotations

import logging
from typing import Optional

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from .config import Locator, SiteConfig

LOGGER = logging.getLogger(__name__)


class WebAutomator:
    """Selenium wrapper with sensible defaults."""

    def __init__(self, driver: Optional[WebDriver] = None, headless: bool = True, wait_time: int = 30) -> None:
        self._driver = driver
        self._external_driver = driver is not None
        self.headless = headless
        self.wait_time = wait_time

    def __enter__(self) -> "WebAutomator":
        if self._driver is None:
            options = webdriver.ChromeOptions()
            if self.headless:
                options.add_argument("--headless=new")
            options.add_argument("--disable-gpu")
            options.add_argument("--no-sandbox")
            self._driver = webdriver.Chrome(options=options)
            LOGGER.debug("Chrome WebDriver initialisiert (headless=%s)", self.headless)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._driver and not self._external_driver:
            self._driver.quit()
            LOGGER.debug("WebDriver beendet")
        self._driver = None

    @property
    def driver(self) -> WebDriver:
        if self._driver is None:
            raise RuntimeError("WebDriver ist nicht initialisiert")
        return self._driver

    def submit_forgot_password(self, config: SiteConfig, username: str) -> None:
        LOGGER.info("Starte Passwort-zurücksetzen Prozess für %s", config.website)
        self.driver.get(config.forgot_password_url)
        self._fill_field(config.username_locator, username)
        self._click(config.submit_locator)
        if config.confirmation_locator:
            self._wait_for_locator(config.confirmation_locator)
        if config.confirmation_text:
            self._ensure_text_present(config.confirmation_text)

    def set_new_password(self, config: SiteConfig, password: str) -> None:
        if not config.password_field_locator:
            raise ValueError("Keine Konfiguration für Passwortfeld vorhanden")
        self._fill_field(config.password_field_locator, password)
        if config.confirm_password_field_locator:
            self._fill_field(config.confirm_password_field_locator, password)
        if config.finalize_locator:
            self._click(config.finalize_locator)

    def open_url(self, url: str) -> None:
        LOGGER.debug("Öffne URL: %s", url)
        self.driver.get(url)

    def _fill_field(self, locator: Locator, value: str) -> None:
        element = self._wait_for_locator(locator)
        element.clear()
        element.send_keys(value)

    def _click(self, locator: Locator) -> None:
        element = self._wait_for_locator(locator)
        element.click()

    def _wait_for_locator(self, locator: Locator):
        by, value = locator.to_selenium()
        LOGGER.debug("Warte auf Element (%s, %s)", by, value)
        try:
            return WebDriverWait(self.driver, self.wait_time).until(
                EC.presence_of_element_located((by, value))
            )
        except TimeoutException as exc:
            LOGGER.error("Timeout beim Warten auf Locator (%s, %s)", by, value)
            raise exc

    def _ensure_text_present(self, text: str) -> None:
        LOGGER.debug("Prüfe, ob Text '%s' auf der Seite vorhanden ist", text)
        try:
            WebDriverWait(self.driver, self.wait_time).until(
                EC.text_to_be_present_in_element((By.TAG_NAME, "body"), text)
            )
        except TimeoutException as exc:
            LOGGER.error("Text '%s' wurde nicht gefunden", text)
            raise exc
