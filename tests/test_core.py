import json
import re
from datetime import datetime
from pathlib import Path

import pytest

from deltaboard.demo import Demo
from deltaboard.energy import EnergyCounter
from deltaboard.monitor import Monitor
from deltaboard.store import Store
from deltaboard.web import create_app

NOON = datetime(2026, 6, 1, 12).timestamp()
STATIC = Path(__file__).resolve().parent.parent / "deltaboard" / "static"


class Clock:
    now = NOON

    def __call__(self):
        return self.now


@pytest.fixture
def monitor():
    return Monitor(Store(":memory:"), ac_control=True, clock=Clock())


def test_energy_counts_short_steps_but_not_gaps():
    e = EnergyCounter()
    for t in (0, 60, 120, 1000):  # the last step is a gap
        e.update({"ac_in_w": 600, "out_w": 60}, NOON + t)
    assert e.day["grid"] == pytest.approx(20) and e.day["out"] == pytest.approx(2)


def test_energy_starts_again_at_midnight():
    midnight = datetime(2026, 6, 2).timestamp()
    e = EnergyCounter()
    e.update({"ac_in_w": 600}, midnight - 90)
    e.update({"ac_in_w": 600}, midnight - 30)
    e.update({"ac_in_w": 600}, midnight + 30)
    assert e.day["date"] == "2026-06-02" and e.day["grid"] == pytest.approx(10)


def test_car_charger_is_not_solar():
    e = EnergyCounter()
    for t in (0, 60):
        e.update({"pv_l_w": 60, "pv_l_type": 1, "pv_h_w": 120}, NOON + t)
    assert e.day["car"] == pytest.approx(1) and e.day["pv"] == pytest.approx(2)


def test_history_and_day_survive_restart(tmp_path):
    path, clock = tmp_path / "a.db", Clock()
    first = Monitor(Store(path), clock=clock)
    for t in (0, 60):
        first.publish({"soc": 50, "in_w": 600, "ac_in_w": 600}, NOON + t)
    clock.now = NOON + 120
    second = Monitor(Store(path), clock=clock)
    second.publish({"soc": 52, "in_w": 0}, NOON + 120)
    data = second.snapshot()
    assert len(data["history"]) == 432 and data["history"][-1]["soc"] == pytest.approx(50.7, abs=0.1)
    assert data["latest"]["day"]["grid"] == pytest.approx(10)


def test_ac_charge_limits(monitor):
    assert monitor.request_ac_charge(1500) == "offline"
    monitor.publish({"ac_chg_max": 2900})
    for bad in (None, True, "1500", 399, 2901, 1500.5):
        assert monitor.request_ac_charge(bad) == "range"
    assert monitor.take_ac_charge() is None
    assert monitor.request_ac_charge(1500) is None and monitor.live_wanted()
    assert monitor.take_ac_charge() == 1500 and monitor.take_ac_charge() is None


def test_ac_charge_request_expires(monitor):
    monitor.publish({"ac_chg_max": 2900})
    monitor.request_ac_charge(1500)
    monitor.clock.now += 31
    assert monitor.take_ac_charge() is None


def test_ac_charge_is_off_by_default():
    m = Monitor(Store(":memory:"))
    m.publish({"ac_chg_max": 2900})
    assert m.request_ac_charge(1500) == "disabled"


def test_web_rejects_other_sites(monitor):
    monitor.publish({"ac_chg_max": 2900})
    client = create_app(monitor).test_client()
    post = lambda **h: client.post("/api/ac-charging", json={"watts": 1500}, headers=h).status_code  # noqa: E731
    assert post(**{"Sec-Fetch-Site": "cross-site"}) == 403 and monitor.take_ac_charge() is None
    assert post(**{"Sec-Fetch-Site": "same-origin"}) == 200 and monitor.take_ac_charge() == 1500


def test_demo_fills_the_page(monitor):
    Demo(monitor).fill_history()
    data = monitor.snapshot()
    assert sum("soc" in p for p in data["history"]) > 420
    assert all(5 <= p["soc"] <= 100 for p in data["history"] if "soc" in p)
    assert data["latest"]["day"]["pv"] > 0


def test_translations_are_complete():
    en, de = (json.loads((STATIC / "lang" / f"{x}.json").read_text(encoding="utf-8")) for x in ("en", "de"))
    assert en.keys() == de.keys()
    source = "".join((STATIC / f).read_text(encoding="utf-8") for f in ("app.js", "display.js", "index.html", "login.html", "login.js"))
    used = set(re.findall(r'\bt\("([\w.]+)"', source)) | set(re.findall(r'data-t="([\w.]+)"', source))
    assert used and used <= en.keys()
    for key in en:
        assert set(re.findall(r"\{\w+\}", en[key])) == set(re.findall(r"\{\w+\}", de[key])), key
