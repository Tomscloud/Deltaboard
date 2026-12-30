"""EcoFlow DELTA Pro 3 over Bluetooth LE.

The power station accepts a single Bluetooth connection. The reader therefore connects once
a minute, reads, and disconnects again, so the phone app can take the slot in between. Only
while the page is open it stays connected and updates every few seconds.

Read-only with one exception: the AC charging power (set_ac_charging_speed), and only if the
owner switched it on in the setup. Never call any other set_*/enable_* function: people run
routers, servers and fridges on the outputs of this device.
"""
import asyncio
import logging
import time

from bleak import BleakScanner
from bleak_retry_connector import close_stale_connections_by_address

from . import eflib
from .eflib.devices import delta_pro_3
from .eflib.pb import mr521_pb2
from .monitor import AC_CHARGE_MIN

# eflib warns about every disconnect, here that is routine once a minute
# (a handler, because eflib sets the level of its loggers itself)
_errors_only = logging.StreamHandler()
_errors_only.setLevel(logging.ERROR)
logging.getLogger(eflib.__name__).addHandler(_errors_only)
logging.getLogger(eflib.__name__).propagate = False

INTERVAL_SECONDS = 60
SCAN_SECONDS = 12
AUTH_SECONDS = 30
DATA_SECONDS = 20
SETTLE_SECONDS = 3  # values arrive in several packets
LIVE_STEP_SECONDS = 2
RETRY_SECONDS = 15

FIELDS = {
    "soc": "battery_level",
    "soh": "state_of_health",
    "in_w": "input_power",
    "out_w": "output_power",
    "ac_in_w": "ac_input_power",
    "p58_in_w": "ac_5p8_in_power",
    "p58_out_w": "ac_5p8_out_power",
    "pv_l_w": "dc_lv_input_power",
    "pv_h_w": "dc_hv_input_power",
    "ac_lv_w": "ac_lv_output_power",
    "ac_hv_w": "ac_hv_output_power",
    "dc12_w": "dc12v_output_power",
    "usbc1_w": "usbc_output_power",
    "usbc2_w": "usbc2_output_power",
    "usba1_w": "usba_output_power",
    "usba2_w": "usba2_output_power",
    "ac_lv_on": "ac_lv_port",
    "ac_hv_on": "ac_hv_port",
    "dc12_on": "dc_12v_port",
    "ac_plugged": "plugged_in_ac",
    "ac_chg_w": "ac_charging_speed",  # configured limit, not the current power
    "ac_chg_max": "ac_charging_power_max",
    "chg_min": "remaining_time_charging",
    "dsg_min": "remaining_time_discharging",
    "limit_min": "battery_charge_limit_min",
    "limit_max": "battery_charge_limit_max",
    "temp": "cell_temperature",
    "fan": "fan_running",
    "error": "error_code",
}
# values the library does not expose, read straight from the same status message
RAW = {
    "bms_w": "pow_get_bms",  # battery: negative = discharging
    "ac_hz": "ac_out_freq",
    "pv_l_type": "plug_in_info_pv_l_type",
    "pv_h_type": "plug_in_info_pv_h_type",
    "pv_l_flag": "plug_in_info_pv_l_flag",  # 1 = something plugged in and recognised
    "pv_h_flag": "plug_in_info_pv_h_flag",
    "pv_l_chg": "plug_in_info_pv_l_charger_flag",
    "pv_h_chg": "plug_in_info_pv_h_charger_flag",
    "pv_l_flow": "flow_info_pv_l",
    "pv_h_flow": "flow_info_pv_h",
    "temp_min": "bms_min_cell_temp",
    "ac_standby": "ac_standby_time",  # 0 = never switch off by itself
    "dc_standby": "dc_standby_time",
    "dev_standby": "dev_standby_time",
    "out_memory": "output_power_off_memory",
    "beep": "en_beep",
    "fan_err": "pcs_fan_err_flag",
    "err_bms": "bms_err_code",
    "err_pd": "pd_err_code",
    "err_mppt": "mppt_err_code",
    "err_llc": "llc_err_code",
    "err_inv": "llc_inv_err_code",
}
REQUIRED = ("battery_level", "input_power", "output_power")


class Device(delta_pro_3.Device):
    """DELTA Pro 3 that also keeps the RAW fields."""

    raw = None

    async def data_parse(self, packet):
        if packet.src == 0x02 and packet.cmd_set == 0xFE and packet.cmd_id == 0x15:
            msg = mr521_pb2.DisplayPropertyUpload()
            msg.ParseFromString(packet.payload)
            self.raw = self.raw or {}
            for key, name in RAW.items():
                if msg.HasField(name):
                    self.raw[key] = getattr(msg, name)
        return await super().data_parse(packet)


def _plain(value):
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return round(float(value), 1)
    return None


def read_values(device):
    values = {key: _plain(getattr(device, name)) for key, name in FIELDS.items()}
    values.update((key, _plain(value)) for key, value in (device.raw or {}).items())
    return values


async def scan(seconds=SCAN_SECONDS, serial=None):
    """Devices in range as {serial: (ble_device, advertisement)}; stops early at `serial`."""
    found, done = {}, asyncio.Event()

    def seen(ble_device, advertisement):
        raw = eflib.sn_from_advertisement(advertisement)
        if raw and raw.startswith(delta_pro_3.Device.SN_PREFIX):
            sn = raw.decode("ascii", "replace")
            found[sn] = (ble_device, advertisement)
            if sn == serial:
                done.set()

    async with BleakScanner(seen):
        try:
            await asyncio.wait_for(done.wait(), seconds)
        except TimeoutError:
            pass
    return found


async def apply_ac_charge(device, monitor):
    watts = monitor.take_ac_charge()
    if watts is None or not monitor.ac_control:
        return
    top = device.ac_charging_power_max
    if top is None or not AC_CHARGE_MIN <= watts <= top:
        print(f"AC charging power {watts} W rejected (max {top})", flush=True)
        return
    await device.set_ac_charging_speed(watts)
    print(f"AC charging power set to {watts} W (was {device.ac_charging_speed})", flush=True)


async def session(config, monitor=None):
    """Connect and return one reading. With a monitor: publish it and stay while the page is open."""
    hit = (await scan(serial=config.serial)).get(config.serial)
    if not hit:
        raise RuntimeError("device not visible (EcoFlow app connected or out of range)")
    device = Device(*hit, config.serial).with_disabled_reconnect()
    try:
        await device.connect(config.user_id, max_attempts=2)
        async with asyncio.timeout(AUTH_SECONDS):
            result = await device.wait_until_authenticated_or_error()
        if not device.connection_state.authenticated:
            raise RuntimeError(f"login on the device failed: {result}")
        async with asyncio.timeout(DATA_SECONDS):
            while any(getattr(device, name) is None for name in REQUIRED):
                await asyncio.sleep(0.3)
        await asyncio.sleep(SETTLE_SECONDS)
        values = read_values(device)
        if monitor is None:
            return values
        monitor.publish(values)
        seen, quiet_since = device.last_data_received, time.monotonic()
        while monitor.live_wanted() and device.connection_state.authenticated:
            await apply_ac_charge(device, monitor)
            await asyncio.sleep(LIVE_STEP_SECONDS)
            if device.last_data_received != seen:
                seen, quiet_since = device.last_data_received, time.monotonic()
                monitor.publish(read_values(device))
            elif time.monotonic() - quiet_since > DATA_SECONDS:
                break  # link is up but silent: reconnect
        return values
    finally:
        try:
            async with asyncio.timeout(10):
                await device.disconnect()
        except Exception as exc:  # noqa: BLE001
            print(f"disconnect: {type(exc).__name__} {exc}", flush=True)


async def run(config, monitor):
    try:  # a connection left over from a crash would block the only slot
        await close_stale_connections_by_address(config.address)
    except Exception as exc:  # noqa: BLE001
        print(f"Bluetooth: {type(exc).__name__} {exc}", flush=True)
    last_error = ""  # so that the first success is logged too
    while True:
        started = time.monotonic()
        try:
            values = await session(config, monitor)
            if last_error is not None:
                print(f"connected, battery {values['soc']} %", flush=True)
            last_error = None
        except Exception as exc:  # noqa: BLE001 - keep the loop alive
            text = f"{type(exc).__name__} {exc}"
            if text != last_error:  # the same error every minute would flood the log
                print(text, flush=True)
            last_error = text
        # after a problem wait the full interval, otherwise a page opened meanwhile starts live mode at once
        wait_until = max(started + INTERVAL_SECONDS, time.monotonic() + RETRY_SECONDS)
        while time.monotonic() < wait_until and (last_error or not monitor.live_wanted()):
            await asyncio.sleep(1)
