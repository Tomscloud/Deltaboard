"""Guided setup in the terminal. Not in the browser: at home the page runs over plain HTTP,
and the EcoFlow password must not travel unencrypted."""
import asyncio
import base64
import getpass
import json
import re
import urllib.request

from werkzeug.security import generate_password_hash

from .config import Config

HOSTS = ("api.ecoflow.com", "api-e.ecoflow.com")
MIN_PASSWORD = 8
SCAN_SECONDS = 25

TEXTS = {
    "id_intro": ("\n1/4 EcoFlow user ID\nThe device only accepts connections with the user ID of its owner.",
                 "\n1/4 EcoFlow-Benutzer-ID\nDas Gerät nimmt nur Verbindungen mit der Benutzer-ID des Besitzers an."),
    "id_choice": ("  1 = sign in to EcoFlow once and fetch it (the password is sent only to EcoFlow and not stored)\n  2 = I know my user ID",
                  "  1 = einmal bei EcoFlow anmelden und abholen (das Passwort geht nur an EcoFlow und wird nicht gespeichert)\n  2 = ich kenne meine Benutzer-ID"),
    "email": ("EcoFlow e-mail: ", "EcoFlow-E-Mail: "),
    "ef_password": ("EcoFlow password (stays invisible): ", "EcoFlow-Passwort (bleibt unsichtbar): "),
    "id_ok": ("User ID received.", "Benutzer-ID erhalten."),
    "id_failed": ("Sign-in failed: {error}", "Anmeldung fehlgeschlagen: {error}"),
    "id_enter": ("User ID (digits only): ", "Benutzer-ID (nur Ziffern): "),
    "scan": ("\n2/4 Device\nClose the EcoFlow app on your phone, it blocks the connection. Searching for {seconds} seconds ...",
             "\n2/4 Gerät\nSchließe die EcoFlow-App am Handy, sie belegt die Verbindung. Suche läuft {seconds} Sekunden ..."),
    "scan_failed": ("Bluetooth does not work here: {error}", "Bluetooth funktioniert hier nicht: {error}"),
    "none": ("No DELTA Pro 3 found. Is the app closed, the device on and nearby?", "Keine DELTA Pro 3 gefunden. Ist die App geschlossen, das Gerät an und in der Nähe?"),
    "again": ("Search again? [Y/n] ", "Noch einmal suchen? [J/n] "),
    "which": ("Which one? ", "Welche? "),
    "testing": ("Found {name}. Testing the connection ...", "{name} gefunden. Verbindung wird getestet ..."),
    "test_ok": ("Connected, battery at {soc} %.", "Verbunden, Akku bei {soc} %."),
    "test_failed": ("The connection failed: {error}\nMost common reasons: the app is still connected, or the user ID does not belong to the device.",
                    "Die Verbindung hat nicht geklappt: {error}\nHäufigste Gründe: Die App ist noch verbunden oder die Benutzer-ID gehört nicht zum Gerät."),
    "retry": ("Try again? [Y/n] ", "Noch einmal versuchen? [J/n] "),
    "password_intro": ("\n3/4 Password for the dashboard (at least {min} characters, not your EcoFlow password)",
                       "\n3/4 Passwort für das Dashboard (mindestens {min} Zeichen, nicht dein EcoFlow-Passwort)"),
    "password": ("New password (stays invisible): ", "Neues Passwort (bleibt unsichtbar): "),
    "repeat": ("Repeat: ", "Wiederholen: "),
    "too_short": ("Too short.", "Zu kurz."),
    "differs": ("The two entries differ.", "Die beiden Eingaben sind verschieden."),
    "ac": ("\n4/4 AC charging power\nThe dashboard only reads. If you want, it may also change the AC charging power.\nEveryone with the dashboard password can then change it.",
           "\n4/4 AC-Ladeleistung\nDas Dashboard liest nur. Auf Wunsch darf es auch die AC-Ladeleistung ändern.\nJeder mit dem Dashboard-Passwort kann sie dann verstellen."),
    "ac_ask": ("Allow this? [y/N] ", "Erlauben? [j/N] "),
    "saved": ("\nDone, the settings are saved.", "\nFertig, die Einstellungen sind gespeichert."),
    "aborted": ("Setup cancelled, nothing changed.", "Einrichtung abgebrochen, nichts geändert."),
}


def fetch_user_id(host, email, password):
    body = json.dumps({
        "scene": "IOT_APP", "appVersion": "1.0.0", "userType": "ECOFLOW",
        "email": email, "password": base64.b64encode(password.encode()).decode(),
        "oauth": {"bundleId": "com.ef.EcoFlow"},
    }).encode()
    req = urllib.request.Request(f"https://{host}/auth/login", data=body, headers={
        "Accept": "application/json", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as res:
        data = json.load(res)
    if str(data.get("code")) != "0":
        raise RuntimeError(data.get("message") or "rejected")
    return str(data["data"]["user"]["userId"])


class Setup:
    def __init__(self, language):
        self.language = language

    def t(self, key, **values):
        return TEXTS[key][self.language == "de"].format(**values)

    def say(self, key, **values):
        print(self.t(key, **values), flush=True)

    def yes(self, key, default):
        answer = input(self.t(key)).strip().lower()
        return answer in ("y", "yes", "j", "ja") if answer else default

    def user_id(self):
        self.say("id_intro")
        while True:
            self.say("id_choice")
            choice = input("> ").strip()
            if choice == "2":
                value = input(self.t("id_enter")).strip()
                if re.fullmatch(r"\d{5,30}", value):
                    return value
            elif choice == "1":
                email = input(self.t("email")).strip()
                password = getpass.getpass(self.t("ef_password"))
                error = None
                for host in HOSTS:
                    try:
                        value = fetch_user_id(host, email, password)
                        self.say("id_ok")
                        return value
                    except Exception as exc:  # noqa: BLE001 - the second host may still work
                        error = exc
                self.say("id_failed", error=error)

    def device(self):
        from .reader import scan
        while True:
            self.say("scan", seconds=SCAN_SECONDS)
            try:
                found = asyncio.run(scan(SCAN_SECONDS))
            except Exception as exc:  # noqa: BLE001 - no adapter, no permission, no BlueZ
                self.say("scan_failed", error=exc)
                found = {}
            if not found:
                self.say("none")
                if not self.yes("again", True):
                    raise KeyboardInterrupt
                continue
            serials = sorted(found)
            pick = 0
            if len(serials) > 1:
                for i, sn in enumerate(serials, 1):
                    print(f"  {i} = {found[sn][0].name} (...{sn[-4:]})")
                answer = input(self.t("which")).strip()
                if not answer.isdigit() or not 1 <= int(answer) <= len(serials):
                    continue
                pick = int(answer) - 1
            return serials[pick], found[serials[pick]][0]

    def test(self, config, name):
        from .reader import session
        while True:
            self.say("testing", name=name)
            try:
                self.say("test_ok", soc=round(asyncio.run(session(config))["soc"]))
                return
            except Exception as exc:  # noqa: BLE001
                self.say("test_failed", error=exc or type(exc).__name__)
            if not self.yes("retry", True):
                raise KeyboardInterrupt

    def password(self):
        self.say("password_intro", min=MIN_PASSWORD)
        while True:
            first = getpass.getpass(self.t("password"))
            if len(first) < MIN_PASSWORD:
                self.say("too_short")
            elif first != getpass.getpass(self.t("repeat")):
                self.say("differs")
            else:
                return generate_password_hash(first)

    def ac_control(self):
        self.say("ac")
        return self.yes("ac_ask", False)


def main():
    """Returns True once everything is saved."""
    setup = Setup("en")
    try:
        if input("Language / Sprache [en/de]: ").strip().lower().startswith("d"):
            setup.language = "de"
        user_id = setup.user_id()
        serial, ble_device = setup.device()
        config = Config(user_id=user_id, serial=serial, address=ble_device.address, password_hash="", language=setup.language)
        setup.test(config, ble_device.name)
        config.password_hash = setup.password()
        config.ac_control = setup.ac_control()
    except (KeyboardInterrupt, EOFError):
        print()
        setup.say("aborted")
        return False
    config.save()
    setup.say("saved")
    return True
