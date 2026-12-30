"""Settings in <data>/config.json, written by the setup, readable only by the service user."""
import json
import os
import secrets
from dataclasses import asdict, dataclass, field
from pathlib import Path

DATA_DIR = Path(os.environ.get("DELTABOARD_DATA", "/var/lib/deltaboard"))


@dataclass
class Config:
    user_id: str
    serial: str
    address: str
    password_hash: str
    language: str = "en"
    ac_control: bool = False
    secret: str = field(default_factory=lambda: secrets.token_hex(32))  # signs the login cookies

    @classmethod
    def load(cls, folder=DATA_DIR):
        try:
            return cls(**json.loads((folder / "config.json").read_text(encoding="utf-8")))
        except FileNotFoundError:
            return None

    def save(self, folder=DATA_DIR):
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / "config.tmp"
        tmp.unlink(missing_ok=True)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)
        os.replace(tmp, folder / "config.json")
