<p align="center"><b>English</b> | <a href="README.de.md">Deutsch</a></p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/logo-dark.svg">
    <img src="assets/logo/logo-light.svg" alt="Deltaboard" width="520">
  </picture>
</p>

# Deltaboard: unofficial EcoFlow DELTA Pro 3 dashboard

**Local monitoring for the EcoFlow DELTA Pro 3 over Bluetooth, without the cloud.** Deltaboard reads your power station directly and shows battery, solar, input and output in the browser, in your own network. Self-hosted on a small Linux computer, with an install script or Docker.

> Not affiliated with, endorsed by or supported by EcoFlow. Use at your own risk.

![Deltaboard in the browser, demo data](assets/screenshots/desktop-en.png)

## What it shows

- Battery level, input and output in watts, with amps for the 230 V and 12 V connections
- Time until full or empty
- History of the last 36 hours and solar power of today
- Energy per source today: grid, solar, car
- Safety check: automatic switch-off, errors, load, temperature, fan
- Optional: a slider for the AC charging power

English and German, for desktop and phone.

<img src="assets/screenshots/phone-en.png" alt="Deltaboard on a phone, demo data" width="300">

## Good to know first

- **Only one Bluetooth connection:** The DELTA Pro 3 accepts one connection at a time. While the EcoFlow app is connected over Bluetooth, Deltaboard gets no data. The other way round, Deltaboard connects once a minute for a few seconds, and permanently while the page is open.
- **Read-only by default:** The only thing Deltaboard can change is the AC charging power, and only if you allow it during setup. It never switches outputs.
- **Other models are not supported.**

## What you need

- An EcoFlow DELTA Pro 3 and the EcoFlow account it is registered to
- A Linux computer with Bluetooth near the power station, for example a mini PC or a Raspberry Pi
- Either Debian 13, Ubuntu 24.04 or newer (Python 3.12 or newer), or Docker on Linux

## Try it without a device

The demo runs with invented values, also on Windows and macOS. You need Python 3.12 or newer. In the downloaded folder:

```sh
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m deltaboard demo
```

Then open <http://127.0.0.1:8080>.

## Installation

Choose one of the two ways. Close the EcoFlow app on your phone first. Both start with the download (if `git` is missing: `sudo apt install git`):

```sh
git clone https://github.com/Tomscloud/Deltaboard.git
cd Deltaboard
```

### Way 1: installation script

```sh
sudo ./install.sh
```

The script installs the program as a service and starts a guided setup.

| Task | Command |
|---|---|
| Change the settings | `sudo deltaboard setup` |
| Show the log | `sudo deltaboard log` |
| Update | `git pull`, then `sudo ./install.sh` |
| Uninstall | `sudo deltaboard uninstall` |

### Way 2: Docker

Linux only. Docker Desktop on Windows and macOS cannot reach the Bluetooth adapter. The host needs BlueZ (`sudo apt install bluez`).

```sh
docker compose build
docker compose run --rm dashboard setup
docker compose up -d
```

| Task | Command |
|---|---|
| Change the settings | `docker compose stop`, then `docker compose run --rm dashboard setup`, then `docker compose up -d` |
| Show the log | `docker compose logs -f` |
| Update | `git pull`, then `docker compose build` and `docker compose up -d` |
| Remove, including settings and history | `docker compose down -v` |

### The setup asks four things

1. **EcoFlow user ID.** The power station only accepts connections with the ID of its owner. Deltaboard can fetch it by signing in to EcoFlow once. The password goes only to EcoFlow and is not stored. If you know your ID, enter it directly.
2. **Device.** It searches for the power station and tests the connection.
3. **Password for the dashboard.** Choose a new one, not your EcoFlow password.
4. **AC charging power.** Whether the dashboard may change it. The default is no.

Afterwards open `http://<address of the computer>:8080` in the browser.

## Problems

| Problem | What helps |
|---|---|
| Device not found, "no connection" | Close the EcoFlow app completely or switch off Bluetooth on the phone. Move the computer closer. |
| Still not found | Some users report that the DELTA Pro 3 is not recognised with certain firmware versions. Please open an issue with your firmware version. |
| Connection test fails | The user ID must belong to the account the power station is registered to. |
| `Bluetooth does not work here` | Check with `bluetoothctl list` whether Linux knows the adapter. Some adapters need a firmware package, on Debian `firmware-iwlwifi` for Intel or `firmware-realtek` for Realtek. |
| Python is too old | Debian 12 and older have no Python 3.12. Use Docker there. |
| Page not reachable | Is port 8080 blocked by a firewall or used by another program? |
| Proxmox | Use a small VM and pass the Bluetooth adapter through as a USB device. |

## Security

- The page is protected by a password and meant for your home network. The connection is plain HTTP, so **do not open the port to the internet**. For access from outside use a VPN.
- Behind a reverse proxy, pass on the original `Host` header, otherwise the login is rejected.
- User ID, serial number and Bluetooth address are stored only on your computer, in `/var/lib/deltaboard` or in the Docker volume.

## How exact are the values?

The device sends power in watts. Deltaboard calculates energy (kWh) from it, so the values can differ from the app. Amps are calculated too, with 230 V and 12.6 V. At 60 Hz no AC amps are shown, because the voltage is then unclear.

## Tested with

| | |
|---|---|
| Device | one DELTA Pro 3, European version (230 V, 50 Hz) |
| System | Debian 13 on x86-64, installation script and Docker |
| Not tested yet | Raspberry Pi, Ubuntu, versions with 120/240 V, fetching the user ID by signing in |

Does it work on yours? Ideas, questions and experiences are welcome in the [Discussions](https://github.com/Tomscloud/Deltaboard/discussions). If something does not work, please open an [issue](https://github.com/Tomscloud/Deltaboard/issues) with your system and firmware version. Never post your serial number, user ID or passwords.

## Development

```sh
pip install pytest
python -m pytest
```

The texts are in `deltaboard/static/lang`. The tests check that both languages are complete.

## Thanks and licence

The Bluetooth protocol comes from [rabits/ha-ef-ble](https://github.com/rabits/ha-ef-ble), an integration for Home Assistant. Without that work this project would not exist. The charts use [Chart.js](https://www.chartjs.org).

[Apache License 2.0](LICENSE), third-party notices in [NOTICE](NOTICE). "EcoFlow" and "DELTA Pro 3" are trademarks of their owner and only name the supported device.
