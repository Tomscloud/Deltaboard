import asyncio
import json
import logging
import sys

import pytest
from werkzeug.security import generate_password_hash

from deltaboard import reader, setup
from deltaboard.config import Config
from deltaboard.monitor import Monitor
from deltaboard.store import Store
from deltaboard.web import LOCK_SECONDS, MAX_FAILURES, Throttle, create_app

PASSWORD = "only-for-tests"


@pytest.fixture
def config():
    return Config(user_id="12345", serial="MR51TEST", address="00:00:00:00:00:00",
                  password_hash=generate_password_hash(PASSWORD), ac_control=True)


@pytest.fixture
def client(config):
    monitor = Monitor(Store(":memory:"), ac_control=True)
    monitor.publish({"ac_chg_max": 2900})
    return create_app(monitor, config).test_client()


def test_nothing_without_login(client):
    for path in ("/api/state", "/api/live"):
        assert client.get(path).status_code == 401
    assert client.post("/api/ac-charging", json={"watts": 1500}).status_code == 401
    for path in ("/", "/app.js", "/index.html"):
        assert client.get(path).headers["Location"] == "/login"
    for path in ("/login", "/favicon.svg", "/style.css", "/lang/de.json"):
        assert client.get(path).status_code == 200


def test_login_and_logout(client):
    assert client.post("/login", json={"password": "wrong"}).status_code == 403
    assert client.post("/login", json=[1]).status_code == 403
    ok = client.post("/login", json={"password": PASSWORD})
    assert ok.status_code == 200
    assert "HttpOnly" in ok.headers["Set-Cookie"] and "SameSite=Strict" in ok.headers["Set-Cookie"]
    assert client.get("/api/live").status_code == 200
    assert client.post("/api/ac-charging", json={"watts": 1500}).status_code == 200
    client.post("/logout")
    assert client.get("/api/live").status_code == 401


def test_other_origin_is_rejected_even_when_logged_in(client):
    client.post("/login", json={"password": PASSWORD})
    post = lambda origin: client.post("/api/ac-charging", json={"watts": 1500}, headers={"Origin": origin}).status_code  # noqa: E731
    assert post("http://evil.example") == 403 and post("null") == 403
    assert post("http://localhost") == 200


def test_too_many_attempts(client):
    for _ in range(MAX_FAILURES):
        client.post("/login", json={"password": "wrong"})
    assert client.post("/login", json={"password": PASSWORD}).status_code == 429


def test_block_ends():
    now = [0.0]
    throttle = Throttle(lambda: now[0])
    for _ in range(MAX_FAILURES):
        throttle.failed("a")
    assert throttle.blocked("a") and not throttle.blocked("b")
    now[0] += LOCK_SECONDS + 1
    assert not throttle.blocked("a")


def test_config_round_trip(tmp_path, config):
    assert Config.load(tmp_path) is None
    config.save(tmp_path)
    config.save(tmp_path)
    assert Config.load(tmp_path) == config
    if sys.platform != "win32":
        assert (tmp_path / "config.json").stat().st_mode & 0o077 == 0


class FakeDevice:
    ac_charging_power_max, ac_charging_speed = 2900, 1000

    def __init__(self):
        self.sent = []

    async def set_ac_charging_speed(self, watts):
        self.sent.append(watts)


def test_reader_sends_only_when_allowed():
    for allowed in (True, False):
        monitor, device = Monitor(Store(":memory:"), ac_control=allowed), FakeDevice()
        for watts in (1500, 399, 2901):
            monitor._wanted = (watts, monitor.clock())
            asyncio.run(reader.apply_ac_charge(device, monitor))
        assert device.sent == ([1500] if allowed else [])


def test_reader_fields_exist():
    names = {f.name for f in reader.mr521_pb2.DisplayPropertyUpload.DESCRIPTOR.fields}
    assert set(reader.RAW.values()) <= names
    assert all(hasattr(reader.Device, name) for name in reader.FIELDS.values())


def test_setup_asks_and_saves(tmp_path, monkeypatch, capsys):
    answers = iter(["de", "1", "me@example.org", "2", "abc", "2", "1234567", ""])
    secrets = iter(["ef-secret", "short", PASSWORD, "different", PASSWORD, PASSWORD])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))
    monkeypatch.setattr(setup.getpass, "getpass", lambda *_: next(secrets))

    def reject(*_):
        raise RuntimeError("rejected")

    async def scan(*_):
        return {"MR51TEST": (type("D", (), {"address": "00:00:00:00:00:00", "name": "EF-TEST"}), None)}

    async def session(_):
        return {"soc": 76.4}

    monkeypatch.setattr(setup, "fetch_user_id", reject)
    monkeypatch.setattr(reader, "scan", scan)
    monkeypatch.setattr(reader, "session", session)
    monkeypatch.setattr(Config.save, "__defaults__", (tmp_path,))
    assert setup.main() is True
    saved = (tmp_path / "config.json").read_text()
    data = json.loads(saved)
    assert data["user_id"] == "1234567" and data["ac_control"] is False and data["language"] == "de"
    assert PASSWORD not in saved and "ef-secret" not in saved + capsys.readouterr().out


def test_library_logs_errors_only(capfd):
    logger = logging.getLogger("deltaboard.eflib.connection - AA")
    logger.setLevel(logging.INFO)
    reader._errors_only.setStream(sys.stderr)
    logger.warning("routine")
    logger.error("real problem")
    assert capfd.readouterr().err.strip() == "real problem"
