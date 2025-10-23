# didactic-octo-umbrella

Dieses Repository enthält ein Skript, das den Prozess zum Zurücksetzen von Passwörtern für mehrere Webseiten automatisiert. Die Lösung liest bestehende Zugangsdaten, interagiert mit den jeweiligen "Passwort vergessen"-Formularen, bestätigt eingehende E-Mails und legt neue Passwörter sicher ab.

## Funktionsumfang

- Einlesen einer CSV-Datei (`passwörter_alt.csv`) mit den Spalten `Website`, `Benutzername`, `Passwort`.
- Validierung der Eingabedaten und Laden einer konfigurierbaren Selektordatei (`config.json`).
- Automatisierte Browser-Interaktionen über Selenium zum Ausfüllen der Passwort-Reset-Formulare.
- Abrufen und Auswerten von Bestätigungslinks per IMAP.
- Generierung starker Passwörter sowie optionale AES-basierte Verschlüsselung der Ausgabedaten.
- Kompatibilitäts-Wrapper für die früheren Hilfsfunktionen `generate_strong_password`,
  `encrypt_password` und `decrypt_password`, sodass vorhandene Skripte aus dem
  Prototyp weiterverwendet werden können.
- Fortschrittsanzeige über `tqdm` und detaillierte Protokollierung in einer Log-Datei.

## Zusammenführung der Varianten

Die aktuelle Codebasis kombiniert die beiden zuvor getrennt entwickelten Automatisierungsskripte.
Die Web-Automatisierungsroutinen, die E-Mail-Verarbeitung sowie die Passwort-Hilfsfunktionen
wurden zu einem einzigen Modulbaum (`password_reset/`) zusammengeführt und teilen sich nun eine
einheitliche Konfigurations- und Logging-Infrastruktur. Dadurch lassen sich sowohl die ursprünglichen
Komponenten als auch die erweiterten Funktionen (z. B. optionale Verschlüsselung, flexible Locator-
Definitionen und Kompatibilitäts-Wrapper) gemeinsam nutzen, ohne dass zwei getrennte Projekte
gewartet werden müssen.

## Voraussetzungen

- Python 3.10 oder höher
- Ein installierter Selenium-WebDriver (z. B. ChromeDriver) passend zum Browser
- Zugriff auf die E-Mail-Inbox (IMAP) der verwendeten Adresse
- Optional: Eine `.env`-Datei für nicht-öffentliche Einstellungen

Installiere die Abhängigkeiten mit:

```bash
pip install -r requirements.txt
```

## Konfiguration

1. **CSV-Eingabe**: Lege eine Datei `passwörter_alt.csv` im Projektverzeichnis ab. Eine Beispiel-
   datei mit zwei Demo-Einträgen ist bereits im Repository enthalten und kann als Vorlage für die
   eigene CSV verwendet werden.
2. **Selektoren**: Passe `config.example.json` an und speichere sie als `config.json`. Jeder Eintrag beschreibt, wie das Skript mit der jeweiligen Webseite interagiert. Locator-Werte können als einfacher CSS-Selektor angegeben werden oder als Objekt mit expliziter Strategie, z. B.:

```json
{
  "submit_locator": {
    "strategy": "xpath",
    "value": "//button[@type='submit']"
  }
}
```

Unterstützte Strategien entsprechen den Selenium-`By`-Werten (`css`, `xpath`, `id`, `name`, `class`, `tag`, `link_text`, `partial_link_text`).
3. **Umgebungsvariablen**: Hinterlege E-Mail-Zugangsdaten (Server, Port, Benutzername, etc.) in einer `.env`-Datei oder setze sie vor dem Start:
   - `EMAIL_SERVER`
   - `EMAIL_PORT`
   - `EMAIL_USERNAME`
   - `EMAIL_USE_SSL` (optional, Standard: `true`)
   - `EMAIL_FOLDER` (optional)
   - `EMAIL_POLL_INTERVAL` (optional)
   - `EMAIL_TIMEOUT` (optional)

Das IMAP-Passwort wird bei jedem Start sicher über die Konsole abgefragt.

## Nutzung

Starte das Skript mit den Standardpfaden:

```bash
python reset_passwords.py
```

Wichtige Optionen:

- `--encrypt`: Speichert neue Passwörter verschlüsselt (empfohlen). Das Master-Passwort wird zur Laufzeit abgefragt.
- `--no-headless`: Öffnet den Browser sichtbar, z. B. zu Debug-Zwecken.
- `--config`, `--input`, `--output`: Anpassen der verwendeten Dateien.
- `--log-file`: Pfad zur Log-Datei (Standard: `logs/password_reset.log`).

Die Ergebnisse werden in `passwörter_neu.csv` abgelegt. Bei aktivierter Verschlüsselung enthält die Datei zusätzlich Metadaten zum verwendeten Verfahren. Mithilfe von `PasswordEncryptor.from_metadata(...)` kann der Salt (Base64) und die Iterationszahl aus diesen Informationen rekonstruiert werden, um Passwörter zu einem späteren Zeitpunkt wieder zu entschlüsseln.

## Sicherheitshinweise

- Hinterlege niemals Passwörter im Klartext innerhalb des Quellcodes oder in nicht verschlüsselten Dateien.
- Bewahre das Master-Passwort sicher auf. Ohne dieses lassen sich verschlüsselte Ausgabedaten nicht rekonstruieren.
- Achte darauf, die Log-Datei regelmäßig zu prüfen und bei Bedarf zu säubern, um sensible Informationen zu entfernen.

## Haftungsausschluss

Automatisierte Passwortänderungen können von einzelnen Diensten eingeschränkt oder blockiert werden. Verwende das Skript verantwortungsbewusst und beachte die Nutzungsbedingungen der jeweiligen Plattformen.
