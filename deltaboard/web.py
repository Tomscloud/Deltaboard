"""Web server: login, static page and a small JSON API."""
import threading
import time
from datetime import timedelta
from urllib.parse import urlsplit

from flask import Flask, jsonify, redirect, request, session
from werkzeug.security import check_password_hash

MAX_FAILURES = 5
LOCK_SECONDS = 60
PUBLIC = {"/login", "/login.html", "/login.js", "/style.css", "/i18n.js", "/icon.svg", "/favicon.svg", "/lang/en.json", "/lang/de.json"}


class Throttle:
    """Blocks an address for a while after several wrong passwords."""

    def __init__(self, clock=time.monotonic):
        self._clock, self._lock, self._failures = clock, threading.Lock(), {}

    def blocked(self, address):
        with self._lock:
            count, since = self._failures.get(address, (0, 0))
            if self._clock() - since > LOCK_SECONDS:
                self._failures.pop(address, None)
                return False
            return count >= MAX_FAILURES

    def failed(self, address):
        with self._lock:
            self._failures[address] = (self._failures.get(address, (0, 0))[0] + 1, self._clock())

    def passed(self, address):
        with self._lock:
            self._failures.pop(address, None)


def _foreign_site():
    """Browsers send Origin with every POST; Sec-Fetch-Site only over HTTPS or localhost."""
    origin = request.headers.get("Origin")
    return (origin is not None and urlsplit(origin).netloc != request.host) or \
        request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"


def create_app(monitor, config=None):
    """Without a config (demo) there is no login."""
    app = Flask(__name__, static_folder="static", static_url_path="")
    app.config.update(
        SECRET_KEY=config.secret if config else None,
        SESSION_COOKIE_NAME="deltaboard",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        MAX_CONTENT_LENGTH=10_000,
    )
    throttle = Throttle()

    @app.before_request
    def guard():
        if request.method not in ("GET", "HEAD", "OPTIONS") and _foreign_site():
            return jsonify({"error": "forbidden"}), 403
        if config is None or request.path in PUBLIC or session.get("ok"):
            return None
        return (jsonify({"error": "login"}), 401) if request.path.startswith("/api/") else redirect("/login")

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    if config:
        @app.get("/login")
        def login_page():
            return redirect("/") if session.get("ok") else app.send_static_file("login.html")

        @app.post("/login")
        def login():
            address = request.remote_addr
            if throttle.blocked(address):
                return jsonify({"error": "blocked"}), 429
            body = request.get_json(silent=True)
            password = body.get("password") if isinstance(body, dict) else None
            if not isinstance(password, str) or not check_password_hash(config.password_hash, password):
                throttle.failed(address)
                return jsonify({"error": "wrong"}), 403
            throttle.passed(address)
            session.clear()
            session["ok"] = session.permanent = True
            return jsonify({"ok": True})

        @app.post("/logout")
        def logout():
            session.clear()
            return jsonify({"ok": True})

    @app.get("/api/state")
    def state():
        return jsonify({**monitor.snapshot(), "login": config is not None})

    @app.get("/api/live")
    def live():
        return jsonify({**monitor.live(), "login": config is not None})

    @app.post("/api/ac-charging")
    def ac_charging():
        body = request.get_json(silent=True)
        error = monitor.request_ac_charge(body.get("watts") if isinstance(body, dict) else None)
        return (jsonify({"error": error}), 400) if error else jsonify({"ok": True})

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Cache-Control"] = "no-store" if request.path.startswith("/api/") else "no-cache"
        return response

    return app
