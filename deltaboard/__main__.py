import argparse
import asyncio
import signal
import sys
import threading

from waitress.server import create_server

from .config import DATA_DIR, Config
from .monitor import Monitor
from .store import Store
from .web import create_app


def demo(port):
    from .demo import Demo, demo_clock
    monitor = Monitor(Store(":memory:"), ac_control=True, demo=True, clock=demo_clock())
    Demo(monitor).start()
    print(f"Demo: http://127.0.0.1:{port}", flush=True)
    create_server(create_app(monitor), host="127.0.0.1", port=port, threads=8).run()


async def read(config, monitor):
    from .reader import run
    # stop = cancel, so that the reader still disconnects; otherwise BlueZ keeps the only slot
    task = asyncio.current_task()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, task.cancel)
    await run(config, monitor)


def run(host, port):
    config = Config.load()
    if config is None:
        sys.exit("Not set up yet, run the setup first.")
    monitor = Monitor(Store(DATA_DIR / "history.db"), ac_control=config.ac_control)
    server = create_server(create_app(monitor, config), host=host, port=port, threads=8)
    threading.Thread(target=server.run, daemon=True).start()
    print(f"Dashboard on port {port}", flush=True)
    try:
        asyncio.run(read(config, monitor))
    except asyncio.CancelledError:
        pass  # regular stop


def main():
    parser = argparse.ArgumentParser(prog="deltaboard", description="Unofficial dashboard for the EcoFlow DELTA Pro 3")
    parser.add_argument("command", nargs="?", choices=("run", "setup", "demo"), default="run")
    parser.add_argument("--host", default="0.0.0.0", help="address to listen on (run only)")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    if args.command == "demo":
        demo(args.port)
    elif args.command == "setup":
        from .setup import main as setup
        sys.exit(0 if setup() else 1)
    else:
        run(args.host, args.port)


if __name__ == "__main__":
    main()
