"""Energy counters. The device sends no kWh over Bluetooth, so they are derived from power."""
from datetime import datetime

MAX_GAP_SECONDS = 300  # longer gaps are not filled
CAR_TYPES = (1, 3)  # port type of the L input: 1 = car, 3 = DC charger, 2 = solar


def split_power(values):
    """Watts per source; the L input is either solar or a car charger."""
    low, high = values.get("pv_l_w") or 0, values.get("pv_h_w") or 0
    car = low if values.get("pv_l_type") in CAR_TYPES else 0
    return {
        "grid": (values.get("ac_in_w") or 0) + (values.get("p58_in_w") or 0),
        "pv_l": low - car,
        "pv_h": high,
        "pv": low - car + high,
        "car": car,
        "out": values.get("out_w") or 0,
    }


class EnergyCounter:
    """Wh of the current day, plus when each solar input was seen and its peak."""

    def __init__(self, day=None):
        self.day = day or {}
        self._last = None  # (time, power)

    def update(self, values, now):
        date = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
        if self.day.get("date") != date:
            self.day = {"date": date}
        power = split_power(values)
        for key in power:
            self.day.setdefault(key, 0.0)
        if self._last and 0 < now - self._last[0] <= MAX_GAP_SECONDS:
            hours = (now - self._last[0]) / 3600
            for key, watt in power.items():
                self.day[key] = round(self.day[key] + (watt + self._last[1][key]) / 2 * hours, 4)
        self._last = (now, power)
        self._note_solar(values, now)
        return power

    def _note_solar(self, values, now):
        for side in ("pv_l", "pv_h"):
            watt = values.get(f"{side}_w") or 0
            if watt > 0 or values.get(f"{side}_flag") or values.get(f"{side}_type") in (1, 2, 3):
                seen = self.day.setdefault(f"{side}_seen", {"first": int(now), "peak": 0})
                seen["last"] = int(now)
                seen["peak"] = max(seen["peak"], round(watt))
