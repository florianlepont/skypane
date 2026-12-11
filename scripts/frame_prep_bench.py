#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""A throwaway local console for a frame-preparation session at the bench.

Starts the companion on 127.0.0.1 against a fresh, private state directory
seeded from downloaded release assets, adds one administrator with a
one-time session, and removes everything again when it is stopped. It exists
so the Prepare and Reset pages can be driven in a real browser against a
real board without touching production state.

Usage:
  SKYPANE_BENCH_FRAME_MAC=<mac of a registered frame> \\
      server/.venv/bin/python3 scripts/frame_prep_bench.py \\
      --release-dir DIR [--second-hardware] [--port N] [--state-dir DIR] \\
      [--device-base-url https://HOST]

DIR holds one sub-directory per release tag, laid out as
`python3 -m server.firmware.cli import-dir` expects: the app image and its
manifest, plus the three shared boot files (bootloader, partition table,
ota_data image) of that tag.

Invariants:
- The companion is bound to 127.0.0.1 only; there is no option to change it.
- The state directory is created here, must not exist yet or must be empty,
  and no existing state is ever read or copied into it.
- The MAC in SKYPANE_BENCH_FRAME_MAC is registered as an ordinary frame, so
  the pages treat it as already registered; it is never printed or logged and
  is not passed on to the companion's environment.
- The only secret printed is the one-time `sp_session=<token>` cookie pair
  the browser needs, and it is printed once.
- Stopping the launcher (SIGINT or SIGTERM) stops the companion and deletes
  the state directory with its database and sessions.

Exit codes: 0 stopped normally, 1 setup or the companion failed,
2 refused (bad arguments, a state directory that is not fresh, a malformed
frame MAC).
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Mapping
from typing import NamedTuple

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from companion import auth  # noqa: E402
from server import fleet_db, fleet_sessions, hardware  # noqa: E402

FRAME_MAC_ENV = "SKYPANE_BENCH_FRAME_MAC"
LOOPBACK = "127.0.0.1"
APP_PATH = os.path.join(REPO_ROOT, "companion", "app.py")
LOG_NAME = "companion.log"
ADMIN_EMAIL = "bench-admin@example.invalid"
DEFAULT_DEVICE_BASE_URL = "https://bench.example.invalid"
# The same network-free sign-in settings scripts/run-local-verify.sh uses so
# the companion starts; no sign-in is ever attempted here.
SIGN_IN_ENV = {
    "SKYPANE_AUTH0_DOMAIN": "local-verify.example.test",
    "SKYPANE_AUTH0_CLIENT_ID": "local-verify-only",
    "SKYPANE_AUTH0_CLIENT_SECRET": "local-verify-only",
    "SKYPANE_COMPANION_PUBLIC_URL": "https://local-verify.example.test",
    auth.INSECURE_COOKIES_ENV_VAR: "1",
}
STARTUP_DEADLINE_S = 20.0
IMPORT_TIMEOUT_S = 120
PORT_ATTEMPTS = 5
EXIT_FAILED = 1
EXIT_REFUSED = 2


class BenchError(Exception):
    """A refusal or failure with the exit code to end with."""

    def __init__(self, message: str, code: int = EXIT_FAILED) -> None:
        super().__init__(message)
        self.code = code


class Settings(NamedTuple):
    """The validated inputs of one run."""

    release_dir: str
    state_dir: str | None
    port: int
    device_base_url: str
    second_hardware: bool
    frame_mac: str | None


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--release-dir", required=True,
        help="directory holding one sub-directory per release tag")
    parser.add_argument(
        "--state-dir", default=None,
        help="a directory that does not exist yet or is empty (default: a new "
             "private temporary directory)")
    parser.add_argument(
        "--port", type=int, default=0,
        help="loopback port (default: a free one)")
    parser.add_argument(
        "--device-base-url", default=DEFAULT_DEVICE_BASE_URL,
        help="address frames call, written into the pages (default: %(default)s)")
    parser.add_argument(
        "--second-hardware", action="store_true",
        help="list the second hardware type as well")
    return parser.parse_args(argv)


def _checked_frame_mac(environ: Mapping[str, str]) -> str | None:
    """The registered frame's MAC from the environment, normalised, or None when
    the variable is unset or empty. A malformed value is refused without
    echoing it."""
    raw = environ.get(FRAME_MAC_ENV, "").strip().lower()
    if not raw:
        return None
    if not fleet_db.is_mac(raw):
        raise BenchError(
            "%s is not a MAC address of the form aa:bb:cc:dd:ee:ff" % FRAME_MAC_ENV,
            EXIT_REFUSED)
    return raw


def _check_state_dir(path: str | None) -> None:
    """Refuse a state directory that could hold anything already."""
    if path is None or not os.path.lexists(path):
        return
    if not os.path.isdir(path) or os.listdir(path):
        raise BenchError(
            "the state directory already holds data; the bench console only "
            "starts on a fresh, empty one", EXIT_REFUSED)


def _settings(args: argparse.Namespace, environ: Mapping[str, str]) -> Settings:
    release_dir = os.path.abspath(args.release_dir)
    if not os.path.isdir(release_dir):
        raise BenchError("the release directory does not exist", EXIT_REFUSED)
    if not 0 <= args.port <= 65535:
        raise BenchError("the port is out of range", EXIT_REFUSED)
    frame_mac = _checked_frame_mac(environ)
    state_dir = None if args.state_dir is None else os.path.abspath(args.state_dir)
    _check_state_dir(state_dir)
    return Settings(
        release_dir=release_dir, state_dir=state_dir, port=args.port,
        device_base_url=args.device_base_url, second_hardware=args.second_hardware,
        frame_mac=frame_mac)


def _create_state(path: str | None) -> str:
    """The fresh state directory, mode 0700."""
    if path is None:
        return tempfile.mkdtemp(prefix="skypane-bench-")
    os.makedirs(path, exist_ok=True)
    os.chmod(path, 0o700)
    return path


def _child_env(second_hardware: bool) -> dict[str, str]:
    """The environment of a child process: the caller's own minus the frame
    MAC, with the second-hardware gate set exactly as asked."""
    env = dict(os.environ)
    env.pop(FRAME_MAC_ENV, None)
    env.pop(hardware.SECOND_ENV_VAR, None)
    if second_hardware:
        env[hardware.SECOND_ENV_VAR] = "1"
    return env


def _import_releases(state_dir: str, settings: Settings) -> None:
    """Publish every release of the directory into the fresh state through
    the same CLI a deploy uses; at least one must be added."""
    command = [
        sys.executable, "-m", "server.firmware.cli", "--state-dir", state_dir,
        "import-dir", settings.release_dir]
    result = subprocess.run(
        command, cwd=REPO_ROOT, env=_child_env(settings.second_hardware),
        capture_output=True, text=True, timeout=IMPORT_TIMEOUT_S, check=False)
    for line in result.stdout.splitlines() + result.stderr.splitlines():
        print("import: " + line, flush=True)
    if result.returncode != 0:
        raise BenchError("importing the releases failed", EXIT_FAILED)
    if not any(line.startswith("added ") for line in result.stdout.splitlines()):
        raise BenchError("no release was imported from the release directory", EXIT_REFUSED)


def _seed_state(state_dir: str, frame_mac: str | None) -> str:
    """One administrator with one session, plus a registered frame with that
    MAC when one was given. Returns the `sp_session=<token>` cookie pair."""
    conn = fleet_db.connect(state_dir)
    try:
        user_id = fleet_db.add_user(conn, ADMIN_EMAIL, "admin")
        token = auth.new_session_token()
        fleet_sessions.create_session(
            conn, auth.hash_session_token(token), user_id=user_id,
            principal=fleet_sessions.PRINCIPAL_USER, now=int(time.time()))
        if frame_mac is not None:
            fleet_db.add_device(
                conn, frame_mac, "0" * 64, hardware.LEGACY_KEY, user_id,
                name="Bench frame")
    finally:
        conn.close()
    return "%s=%s" % (auth.SESSION_COOKIE_NAME, token)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((LOOPBACK, 0))
        return int(sock.getsockname()[1])


def _launch_companion(state_dir: str, port: int, settings: Settings) -> subprocess.Popen[bytes]:
    env = _child_env(settings.second_hardware)
    env.update(SIGN_IN_ENV)
    env["SKYPANE_DEVICE_BASE_URL"] = settings.device_base_url
    command = [
        sys.executable, APP_PATH, "--bind", LOOPBACK, "--port", str(port),
        "--state-dir", state_dir]
    with open(os.path.join(state_dir, LOG_NAME), "w") as log:
        return subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            env=env, start_new_session=True)


def _read_log(state_dir: str) -> str:
    try:
        with open(os.path.join(state_dir, LOG_NAME)) as fh:
            return fh.read()
    except OSError:
        return ""


def _await_serving(
        proc: subprocess.Popen[bytes], state_dir: str, port: int, stop: threading.Event) -> str:
    """Wait until the child printed its own serving line. Returns "ready",
    "port_taken" (the child lost the port), or "stopped" (a stop signal
    arrived first); a child that dies otherwise is a failure."""
    serving = "companion: serving on %s:%d " % (LOOPBACK, port)
    deadline = time.monotonic() + STARTUP_DEADLINE_S
    while time.monotonic() < deadline:
        if stop.is_set():
            return "stopped"
        output = _read_log(state_dir)
        if serving in output:
            return "ready"
        if proc.poll() is not None:
            if "Address already in use" in output:
                return "port_taken"
            tail = " | ".join(output.strip().splitlines()[-3:])
            raise BenchError(
                "the companion exited before it was serving: " + tail, EXIT_FAILED)
        stop.wait(0.05)
    raise BenchError("the companion did not start serving in time", EXIT_FAILED)


def _stop_child(proc: subprocess.Popen[bytes] | None) -> None:
    """Stop the companion's whole process group, killing it when it does not
    leave on SIGTERM."""
    if proc is None:
        return
    for sig, wait_s in ((signal.SIGTERM, 5), (signal.SIGKILL, 5)):
        if proc.poll() is not None:
            return
        try:
            os.killpg(os.getpgid(proc.pid), sig)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=wait_s)
        except subprocess.TimeoutExpired:
            continue


def _serve(
        state_dir: str, settings: Settings, stop: threading.Event,
) -> tuple[subprocess.Popen[bytes], int, str]:
    """Start the companion, retrying on a lost free-port race when no port
    was asked for. Returns the child, its port and "ready" or "stopped"."""
    attempts = PORT_ATTEMPTS if settings.port == 0 else 1
    for _ in range(attempts):
        port = settings.port or _free_port()
        proc = _launch_companion(state_dir, port, settings)
        try:
            outcome = _await_serving(proc, state_dir, port, stop)
        except BenchError:
            _stop_child(proc)
            raise
        if outcome != "port_taken":
            return proc, port, outcome
    raise BenchError("no free port could be bound on %s" % LOOPBACK, EXIT_FAILED)


def _announce(url: str, state_dir: str, cookie: str, settings: Settings) -> None:
    protected = (
        "a frame is registered (address from %s)" % FRAME_MAC_ENV
        if settings.frame_mac is not None
        else "no frame is registered: %s is not set" % FRAME_MAC_ENV)
    lines = [
        "console: " + url,
        "state: %s (deleted on exit)" % state_dir,
        "cookie: " + cookie,
        "Set that cookie pair in the browser's developer tools for the console's "
        "origin, then open the console address.",
        protected + "; second hardware type "
        + ("enabled" if settings.second_hardware else "off"),
        "Stop with Ctrl-C: the console and its state are removed.",
    ]
    print("\n".join(lines), flush=True)


def _run(settings: Settings, stop: threading.Event) -> int:
    state_dir = _create_state(settings.state_dir)
    proc: subprocess.Popen[bytes] | None = None
    try:
        _import_releases(state_dir, settings)
        cookie = _seed_state(state_dir, settings.frame_mac)
        proc, port, outcome = _serve(state_dir, settings, stop)
        if outcome == "ready":
            url = "http://%s:%d/fleet/prepare" % (LOOPBACK, port)
            _announce(url, state_dir, cookie, settings)
        while not stop.is_set() and proc.poll() is None:
            stop.wait(0.2)
        if not stop.is_set():
            raise BenchError("the companion stopped unexpectedly", EXIT_FAILED)
        return 0
    except BenchError as exc:
        print("bench: %s" % exc, file=sys.stderr, flush=True)
        return exc.code
    finally:
        _stop_child(proc)
        shutil.rmtree(state_dir, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        settings = _settings(args, os.environ)
    except BenchError as exc:
        print("bench: %s" % exc, file=sys.stderr, flush=True)
        return exc.code
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda _signum, _frame: stop.set())
    return _run(settings, stop)


if __name__ == "__main__":
    sys.exit(main())
