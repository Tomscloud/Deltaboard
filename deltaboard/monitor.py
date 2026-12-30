"""Shared state between the data source (Bluetooth reader or demo) and the web server."""
import threading
import time

from .energy import EnergyCounter

RECORD_SECONDS = 50  # live mode delivers every 2 s, the history keeps about one row a minute
STALE_SECONDS = 180  # the reader connects once a minute
LIVE_SECONDS = 20  # live mode ends this long after the last request of the page
REQUEST_SECONDS = 30  # an older request is dropped, never applied later by surprise
AC_CHARGE_MIN = 400  # watts, lower limit of the EcoFlow app


class Monitor:
    def __init__(self, store, ac_control=False, demo=False, clock=time.time):
        self.store, self.ac_control, self.demo, self.clock = store, ac_control, demo, clock
        self._lock = threading.Lock()
        self._energy = EnergyCounter(store.last_day())
        self._latest = None
        self._recorded = 0
        self._live_until = 0
        self._wanted = None  # (watts, time)

    # ---- data source ----

    def publish(self, values, now=None):
        now = now or self.clock()
        with self._lock:
            power = self._energy.update(values, now)
            self._latest = {"ts": int(now), "values": values, "day": dict(self._energy.day)}
            if now - self._recorded < RECORD_SECONDS:
                return
            self._recorded = now
            day = dict(self._energy.day)
        self.store.add(now, values.get("soc"), values.get("in_w"), values.get("out_w"), power["pv"], day)

    def live_wanted(self):
        return self.clock() < self._live_until

    def take_ac_charge(self):
        """Wanted AC charging power in watts, or None. Every request is used only once."""
        with self._lock:
            wanted, self._wanted = self._wanted, None
        if wanted and self.clock() - wanted[1] < REQUEST_SECONDS:
            return wanted[0]
        return None

    # ---- web server ----

    def request_ac_charge(self, watts):
        """Returns an error code or None. Whether the device took it shows in values.ac_chg_w."""
        if not self.ac_control:
            return "disabled"
        with self._lock:
            now, latest = self.clock(), self._latest or {}
            top = latest.get("values", {}).get("ac_chg_max")
            if not top or now - latest["ts"] > STALE_SECONDS:
                return "offline"
            if type(watts) is not int or not AC_CHARGE_MIN <= watts <= top:
                return "range"
            self._wanted = (watts, now)
            self._live_until = now + LIVE_SECONDS
        return None

    def live(self):
        """Current values; keeps the reader connected for a while."""
        now = self.clock()
        self._live_until = now + LIVE_SECONDS
        with self._lock:
            latest = self._latest
        return {"now": int(now), "stale_seconds": STALE_SECONDS, "latest": latest,
                "ac_control": self.ac_control, "demo": self.demo}

    def snapshot(self):
        return {**self.live(), "history": self.store.history(self.clock())}
