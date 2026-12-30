<p align="center"><a href="README.md">English</a> | <b>Deutsch</b></p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/logo-dark.svg">
    <img src="assets/logo/logo-light.svg" alt="Deltaboard" width="520">
  </picture>
</p>

# Deltaboard: inoffizielles Dashboard für die EcoFlow DELTA Pro 3

**Die EcoFlow DELTA Pro 3 lokal über Bluetooth überwachen, ohne Cloud.** Deltaboard liest deine Powerstation direkt aus und zeigt Akku, Solar, Eingang und Ausgang im Browser, im eigenen Netz. Es läuft auf einem kleinen Linux-Rechner, mit Installationsskript oder Docker.

> Kein Produkt von EcoFlow und nicht von EcoFlow unterstützt. Nutzung auf eigene Gefahr.

![Deltaboard im Browser, Demo-Daten](assets/screenshots/desktop-de.png)

## Was es zeigt

- Akkustand, Eingang und Ausgang in Watt, bei den Anschlüssen mit 230 V und 12 V auch in Ampere
- Zeit bis voll oder leer
- Verlauf der letzten 36 Stunden und Solarleistung von heute
- Energie je Quelle heute: Netz, Solar, Kfz
- Schutz-Check: automatische Abschaltung, Fehler, Auslastung, Temperatur, Lüfter
- Auf Wunsch: Schieberegler für die AC-Ladeleistung

Deutsch und Englisch, für PC und Handy.

<img src="assets/screenshots/phone-de.png" alt="Deltaboard am Handy, Demo-Daten" width="300">

## Vorab wichtig

- **Nur eine Bluetooth-Verbindung:** Die DELTA Pro 3 nimmt immer nur eine Verbindung an. Solange die EcoFlow-App per Bluetooth verbunden ist, bekommt Deltaboard keine Daten. Umgekehrt verbindet sich Deltaboard einmal pro Minute für ein paar Sekunden, bei geöffneter Seite dauerhaft.
- **Liest nur:** Ändern kann Deltaboard einzig die AC-Ladeleistung, und nur wenn du es bei der Einrichtung erlaubst. Ausgänge schaltet es nie.
- **Andere Modelle werden nicht unterstützt.**

## Was du brauchst

- Eine EcoFlow DELTA Pro 3 und das EcoFlow-Konto, auf das sie registriert ist
- Einen Linux-Rechner mit Bluetooth in der Nähe, zum Beispiel einen Mini-PC oder Raspberry Pi
- Entweder Debian 13, Ubuntu 24.04 oder neuer (Python ab 3.12), oder Docker unter Linux

## Ohne Gerät ausprobieren

Die Demo läuft mit erfundenen Werten, auch unter Windows und macOS. Du brauchst Python ab 3.12. Im heruntergeladenen Ordner:

```sh
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m deltaboard demo
```

Dann <http://127.0.0.1:8080> öffnen.

## Installation

Wähle einen der beiden Wege. Schließe vorher die EcoFlow-App am Handy. Beide beginnen mit dem Herunterladen (falls `git` fehlt: `sudo apt install git`):

```sh
git clone https://github.com/Tomscloud/Deltaboard.git
cd Deltaboard
```

### Weg 1: Installationsskript

```sh
sudo ./install.sh
```

Das Skript installiert das Programm als Dienst und startet eine geführte Einrichtung.

| Aufgabe | Befehl |
|---|---|
| Einstellungen ändern | `sudo deltaboard setup` |
| Protokoll ansehen | `sudo deltaboard log` |
| Aktualisieren | `git pull`, danach `sudo ./install.sh` |
| Deinstallieren | `sudo deltaboard uninstall` |

### Weg 2: Docker

Nur unter Linux. Docker Desktop unter Windows und macOS erreicht den Bluetooth-Adapter nicht. Der Rechner braucht BlueZ (`sudo apt install bluez`).

```sh
docker compose build
docker compose run --rm dashboard setup
docker compose up -d
```

| Aufgabe | Befehl |
|---|---|
| Einstellungen ändern | `docker compose stop`, dann `docker compose run --rm dashboard setup`, dann `docker compose up -d` |
| Protokoll ansehen | `docker compose logs -f` |
| Aktualisieren | `git pull`, danach `docker compose build` und `docker compose up -d` |
| Entfernen, samt Einstellungen und Verlauf | `docker compose down -v` |

### Die Einrichtung fragt vier Dinge

1. **EcoFlow-Benutzer-ID.** Die Powerstation nimmt nur Verbindungen mit der ID des Besitzers an. Deltaboard kann sie holen, indem es sich einmal bei EcoFlow anmeldet. Das Passwort geht nur an EcoFlow und wird nicht gespeichert. Wer die ID kennt, gibt sie direkt ein.
2. **Gerät.** Es sucht die Powerstation und testet die Verbindung.
3. **Passwort für das Dashboard.** Nimm ein neues, nicht dein EcoFlow-Passwort.
4. **AC-Ladeleistung.** Ob das Dashboard sie ändern darf. Voreinstellung ist nein.

Danach im Browser `http://<Adresse des Rechners>:8080` öffnen.

## Probleme

| Problem | Was hilft |
|---|---|
| Gerät nicht gefunden, "keine Verbindung" | EcoFlow-App ganz schließen oder Bluetooth am Handy ausschalten. Rechner näher heranstellen. |
| Weiterhin nicht gefunden | Einzelne Nutzer berichten, dass die DELTA Pro 3 mit bestimmten Firmware-Versionen nicht erkannt wird. Bitte ein Issue mit deiner Firmware-Version anlegen. |
| Verbindungstest schlägt fehl | Die Benutzer-ID muss zu dem Konto gehören, auf das die Powerstation registriert ist. |
| `Bluetooth funktioniert hier nicht` | Mit `bluetoothctl list` prüfen, ob Linux den Adapter kennt. Manche Adapter brauchen ein Firmware-Paket, unter Debian `firmware-iwlwifi` für Intel oder `firmware-realtek` für Realtek. |
| Python ist zu alt | Debian 12 und älter haben kein Python 3.12. Dort Docker verwenden. |
| Seite nicht erreichbar | Ist Port 8080 durch eine Firewall gesperrt oder von einem anderen Programm belegt? |
| Proxmox | Eine kleine VM verwenden und den Bluetooth-Adapter als USB-Gerät durchreichen. |

## Sicherheit

- Die Seite ist mit einem Passwort geschützt und für das Heimnetz gedacht. Die Verbindung ist einfaches HTTP, deshalb **den Port nicht ins Internet öffnen**. Für den Zugriff von unterwegs ein VPN verwenden.
- Hinter einem Reverse-Proxy den ursprünglichen `Host`-Header weitergeben, sonst wird die Anmeldung abgewiesen.
- Benutzer-ID, Seriennummer und Bluetooth-Adresse liegen nur auf deinem Rechner, in `/var/lib/deltaboard` oder im Docker-Volume.

## Wie genau sind die Werte?

Das Gerät sendet die Leistung in Watt. Die Energie (kWh) rechnet Deltaboard daraus, sie kann von der App abweichen. Auch die Ampere sind gerechnet, mit 230 V und 12,6 V. Bei 60 Hz zeigt es für die Wechselstromanschlüsse keine Ampere, weil die Spannung dann unklar ist.

## Getestet mit

| | |
|---|---|
| Gerät | eine DELTA Pro 3, europäische Version (230 V, 50 Hz) |
| System | Debian 13 auf x86-64, Installationsskript und Docker |
| Noch nicht getestet | Raspberry Pi, Ubuntu, Versionen mit 120/240 V, Abholen der Benutzer-ID per Anmeldung |

Läuft es bei dir? Ideen, Fragen und Erfahrungen gern in den [Discussions](https://github.com/Tomscloud/Deltaboard/discussions). Wenn etwas nicht funktioniert, bitte ein [Issue](https://github.com/Tomscloud/Deltaboard/issues) mit System und Firmware-Version anlegen. Nie Seriennummer, Benutzer-ID oder Passwörter posten.

## Entwicklung

```sh
pip install pytest
python -m pytest
```

Die Texte liegen in `deltaboard/static/lang`. Die Tests prüfen, ob beide Sprachen vollständig sind.

## Dank und Lizenz

Das Bluetooth-Protokoll stammt aus [rabits/ha-ef-ble](https://github.com/rabits/ha-ef-ble), einer Integration für Home Assistant. Ohne diese Arbeit gäbe es das Projekt nicht. Die Diagramme zeichnet [Chart.js](https://www.chartjs.org).

[Apache License 2.0](LICENSE), Hinweise zu Fremdsoftware in [NOTICE](NOTICE). "EcoFlow" und "DELTA Pro 3" sind Marken ihres Inhabers und bezeichnen hier nur das unterstützte Gerät.
