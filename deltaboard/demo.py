"""Demo mode: invented but plausible values, no device needed. The clock starts at 13:15,
so the page always shows a sunny day with a charge in progress."""
import math
import threading
import time
from datetime import datetime

CAPACITY_WH = 4096
AC_MAX = 2900
START_HOUR, START_MINUTE = 13, 15
PLUGGED = range(13 * 60, 14 * 60 + 5)  # minutes of the day with the grid connected
STEP_SECONDS = 60
HISTORY_SECONDS = 36 * 3600


def demo_clock():
    start = datetime.now().replace(hour=START_HOUR, minute=START_MINUTE, second=0, microsecond=0).timestamp()
    real = time.monotonic()
    return lambda: start + time.monotonic() - real


def solar(now):
    hour = (now - datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0).timestamp()) / 3600
    if not 7 < hour < 19:
        return 0
    clouds = 0.82 + 0.12 * math.sin(now / 700) + 0.06 * math.sin(now / 173)
    return 430 * math.sin(math.pi * (hour - 7) / 12) ** 1.6 * clouds


def load(now):
    """Fridge, router and small loads, at times a boiler or a cooker."""
    minute = int(now / 60) % 1440
    watts = 95 + 6 * math.sin(now / 97)
    if minute % 60 < 14:
        watts += 48
    if minute % 720 in range(330, 352):
        watts += 1150
    if minute % 1440 in range(655, 680):
        watts += 600
    return watts


class Demo:
    def __init__(self, monitor):
        self.monitor = monitor
        self.soc, self.limit = 88.0, 1200

    def step(self, now, seconds):
        pv, out = solar(now), load(now)
        local = datetime.fromtimestamp(now)
        plugged = local.hour * 60 + local.minute in PLUGGED
        grid = min(self.limit + out - min(out, pv), AC_MAX) if plugged and self.soc < 100 else 0
        net = grid + pv - out - 32
        self.soc = min(100.0, max(6.0, self.soc + net * seconds / 36 / CAPACITY_WH))
        dc = 18
        self.monitor.publish({
            "soc": round(self.soc, 1), "soh": 100.0, "in_w": round(grid + pv), "out_w": round(out),
            "ac_in_w": round(grid), "p58_in_w": 0, "p58_out_w": 0, "pv_l_w": 0, "pv_h_w": round(pv),
            "ac_lv_w": 0, "ac_hv_w": round(out) - dc, "dc12_w": dc,
            "usbc1_w": 0, "usbc2_w": 0, "usba1_w": 0, "usba2_w": 0,
            "ac_lv_on": False, "ac_hv_on": True, "dc12_on": True, "ac_plugged": plugged,
            "ac_chg_w": self.limit, "ac_chg_max": AC_MAX,
            "chg_min": round((100 - self.soc) / 100 * CAPACITY_WH / net * 60) if net > 10 else 0,
            "dsg_min": round((self.soc - 5) / 100 * CAPACITY_WH / -net * 60) if net < 0 else 0,
            "limit_min": 5, "limit_max": 100, "temp": 27, "temp_min": 24, "fan": grid > 500, "fan_err": 0,
            "error": 0, "err_bms": 0, "err_pd": 0, "err_mppt": 0, "err_llc": 0, "err_inv": 0,
            "bms_w": round(net), "ac_hz": 50, "ac_standby": 0, "dc_standby": 0, "dev_standby": 0, "out_memory": True,
            "pv_l_type": 5, "pv_h_type": 2 if pv > 0 else 5, "pv_l_flag": 0, "pv_h_flag": 1 if pv > 0 else 0,
        }, now)

    def fill_history(self):
        end = self.monitor.clock()
        for i in range(HISTORY_SECONDS // STEP_SECONDS):
            self.step(end - HISTORY_SECONDS + i * STEP_SECONDS, STEP_SECONDS)

    def run(self):
        while True:
            self.limit = self.monitor.take_ac_charge() or self.limit
            self.step(self.monitor.clock(), 2)
            time.sleep(2)

    def start(self):
        self.fill_history()
        threading.Thread(target=self.run, daemon=True).start()
