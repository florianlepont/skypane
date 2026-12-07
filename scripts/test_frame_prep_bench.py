# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests for scripts/frame_prep_bench.py: the throwaway loopback
console for a bench session. Every test starts the real launcher as a
subprocess against a synthetic release directory and talks to it over
loopback; addresses are documentation-range values."""
import hashlib
import json
import os
import re
import signal
import socket
import stat
import subprocess
import sys
import threading
import urllib.parse

import pytest

import skypane_frame_set as built
from companion_app_server import http_request, with_csrf
from server import hardware
from skypane_fw_image import build_image
from skypane_test_support import REPO_ROOT, child_env

LAUNCHER = os.path.join(REPO_ROOT, "scripts", "frame_prep_bench.py")
TAG = "fw-v1.2.2"
LIVE_TYPE = hardware.LEGACY_KEY
SECOND_TYPE = hardware.EVALUATION_KEY
# Addresses from the documentation range (RFC 7042).
LIVE_MAC = "00:00:5e:00:53:2a"
OTHER_MAC = "00:00:5e:00:53:07"
LIVE_MAC_ENV = "SKYPANE_BENCH_LIVE_MAC"
READY_DEADLINE_S = 40


def _manifest(image, **extra):
    manifest = {
        "version": TAG,
        "sha256": hashlib.sha256(image).hexdigest(),
        "size": len(image),
        "released_at": "2026-12-01T00:00:00+00:00",
        "commit": "a" * 40,
        "notes": ["Bench test release"],
    }
    manifest.update(extra)
    return json.dumps(manifest)


def _release_dir(base, second=False):
    """<base>/<TAG>/ with the app pair, the boot files and, when asked, the
    second hardware type's pair."""
    tag_dir = base / TAG
    tag_dir.mkdir(parents=True)
    image = build_image(TAG)
    (tag_dir / ("skypane-%s.bin" % TAG)).write_bytes(image)
    (tag_dir / "release.json").write_text(_manifest(image, hardware_type=LIVE_TYPE))
    if second:
        (tag_dir / ("skypane-%s-%s.bin" % (SECOND_TYPE, TAG))).write_bytes(image)
        (tag_dir / ("release-%s.json" % SECOND_TYPE)).write_text(
            _manifest(image, hardware_type=SECOND_TYPE))
    built.write_tag_dir(tag_dir, TAG)
    return base


class Bench:
    """A running launcher: its parsed banner and its captured output. A
    reader thread drains the output so the launcher never blocks on a pipe."""

    def __init__(self, tmp_path, args, extra_env=None):
        self.tmp = tmp_path / "tmp"
        self.tmp.mkdir(exist_ok=True)
        env = child_env()
        env.pop(LIVE_MAC_ENV, None)
        env["TMPDIR"] = str(self.tmp)
        env.update(extra_env or {})
        self.proc = subprocess.Popen(
            [sys.executable, LAUNCHER] + list(args), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, env=env)
        self.lines = []
        self.url = self.state = self.cookie = None
        self._banner_done = threading.Event()
        self._reader = threading.Thread(target=self._drain, daemon=True)
        self._reader.start()
        if not self._banner_done.wait(READY_DEADLINE_S):
            self.proc.kill()

    def _drain(self):
        for line in self.proc.stdout:
            self.lines.append(line.rstrip("\n"))
            if line.startswith("console: "):
                self.url = line.split(": ", 1)[1].strip()
            elif line.startswith("state: "):
                self.state = line.split(": ", 1)[1].split(" (deleted", 1)[0].strip()
            elif line.startswith("cookie: "):
                self.cookie = line.split(": ", 1)[1].strip()
                self._banner_done.set()
        self._banner_done.set()

    @property
    def origin(self):
        parts = urllib.parse.urlsplit(self.url)
        return "%s://%s" % (parts.scheme, parts.netloc)

    def get(self, path, cookie=True):
        return http_request(self.origin + path, cookie=self.cookie if cookie else None)

    def post(self, path, form):
        return http_request(
            self.origin + path, "POST", data=with_csrf(self.cookie, form), cookie=self.cookie)

    def stop(self, sig=signal.SIGINT):
        if self.proc.poll() is None:
            self.proc.send_signal(sig)
        self.proc.wait(timeout=30)
        self._reader.join(timeout=10)
        return self.proc.returncode

    @property
    def output(self):
        return "\n".join(self.lines)


@pytest.fixture
def start_bench(tmp_path):
    started = []

    def start(args, extra_env=None):
        bench = Bench(tmp_path, args, extra_env)
        started.append(bench)
        return bench

    yield start
    for bench in started:
        if bench.proc.poll() is None:
            # Stopped the way an owner stops it, so the companion child and the
            # state directory never outlive a failed test.
            bench.stop()


def _verdict(bench, mac):
    status, _headers, body = bench.post(
        "/fleet/prepare/check", {"mac": mac, "hardware_type": LIVE_TYPE, "release": TAG})
    assert status == 200
    return json.loads(body)["verdict"]


def test_serves_release(tmp_path, start_bench):
    releases = _release_dir(tmp_path / "releases")
    state = tmp_path / "state"
    bench = start_bench(["--release-dir", str(releases), "--state-dir", str(state)])
    assert bench.cookie and bench.cookie.startswith("sp_session=")

    status, _headers, body = bench.get("/fleet/prepare")
    assert status == 200
    page = body.decode("utf-8")
    assert TAG in page and LIVE_TYPE in page
    assert bench.get("/fleet/reset")[0] == 200
    assert bench.get("/fleet/prepare", cookie=False)[0] != 200

    assert stat.S_IMODE(os.stat(state).st_mode) == 0o700
    held = set(os.listdir(state))
    assert "live_frame_macs.json" not in held and "panel.bin" not in held
    assert "devices" not in held
    secrets_printed = re.findall(r"sp_session=\S+", bench.output)
    assert secrets_printed == [bench.cookie]
    assert bench.stop() == 0


def test_loopback_only(tmp_path, start_bench):
    releases = _release_dir(tmp_path / "releases")
    state = tmp_path / "state"
    bench = start_bench(["--release-dir", str(releases), "--state-dir", str(state)])
    port = urllib.parse.urlsplit(bench.url).port
    assert urllib.parse.urlsplit(bench.url).hostname == "127.0.0.1"
    with open(state / "companion.log") as log:
        assert "serving on 127.0.0.1:%d " % port in log.read()
    # There is no way to ask for another address.
    other = subprocess.run(
        [sys.executable, LAUNCHER, "--release-dir", str(releases), "--bind", "0.0.0.0"],
        capture_output=True, text=True, env=child_env(), timeout=60)
    assert other.returncode == 2
    assert bench.stop() == 0


@pytest.mark.parametrize("held", ["fleet.db", "panel.bin"])
def test_refuses_existing_state(tmp_path, held):
    releases = _release_dir(tmp_path / "releases")
    state = tmp_path / "existing"
    state.mkdir()
    (state / held).write_bytes(b"existing")
    result = subprocess.run(
        [sys.executable, LAUNCHER, "--release-dir", str(releases), "--state-dir", str(state)],
        capture_output=True, text=True, env=child_env(), timeout=60)
    assert result.returncode == 2
    assert "already holds data" in result.stderr
    assert "sp_session" not in result.stdout + result.stderr
    assert os.listdir(state) == [held]
    assert (state / held).read_bytes() == b"existing"


def test_refuses_a_missing_release_directory_and_creates_nothing(tmp_path):
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    env = child_env()
    env["TMPDIR"] = str(scratch)
    result = subprocess.run(
        [sys.executable, LAUNCHER, "--release-dir", str(tmp_path / "absent")],
        capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == 2
    assert os.listdir(scratch) == []


def test_live_mac_from_environment(tmp_path, start_bench):
    releases = _release_dir(tmp_path / "releases")
    state = tmp_path / "state"
    bench = start_bench(
        ["--release-dir", str(releases), "--state-dir", str(state)],
        {LIVE_MAC_ENV: LIVE_MAC.upper()})
    record = json.loads((state / "live_frame_macs.json").read_text())
    assert record == {"macs": [LIVE_MAC]}
    assert _verdict(bench, LIVE_MAC) == "live"
    assert _verdict(bench, OTHER_MAC) == "new"
    assert bench.stop() == 0
    log_and_output = bench.output.lower()
    bare = LIVE_MAC.replace(":", "")
    assert LIVE_MAC not in log_and_output and bare not in log_and_output


def test_live_mac_is_never_written_to_the_companion_log(tmp_path, start_bench):
    releases = _release_dir(tmp_path / "releases")
    state = tmp_path / "state"
    bench = start_bench(
        ["--release-dir", str(releases), "--state-dir", str(state)], {LIVE_MAC_ENV: LIVE_MAC})
    assert _verdict(bench, LIVE_MAC) == "live"
    log = (state / "companion.log").read_text().lower()
    assert LIVE_MAC not in log and LIVE_MAC.replace(":", "") not in log
    assert bench.stop() == 0


def test_without_the_live_mac_no_live_record_is_written(tmp_path, start_bench):
    releases = _release_dir(tmp_path / "releases")
    state = tmp_path / "state"
    bench = start_bench(["--release-dir", str(releases), "--state-dir", str(state)])
    assert not (state / "live_frame_macs.json").exists()
    assert _verdict(bench, LIVE_MAC) == "new"
    assert bench.stop() == 0
    assert "NOT protected" in bench.output


def test_a_malformed_live_mac_is_refused_without_echoing_it(tmp_path):
    releases = _release_dir(tmp_path / "releases")
    state = tmp_path / "state"
    env = child_env()
    env[LIVE_MAC_ENV] = "not-a-mac-zz"
    result = subprocess.run(
        [sys.executable, LAUNCHER, "--release-dir", str(releases), "--state-dir", str(state)],
        capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == 2
    assert "not-a-mac-zz" not in result.stdout + result.stderr
    assert not state.exists()


def test_second_hardware_flag(tmp_path, start_bench):
    releases = _release_dir(tmp_path / "releases", second=True)
    plain = start_bench(["--release-dir", str(releases)])
    page = plain.get("/fleet/prepare")[2].decode("utf-8")
    assert LIVE_TYPE in page and SECOND_TYPE not in page
    assert plain.stop() == 0

    both = start_bench(["--release-dir", str(releases), "--second-hardware"])
    page = both.get("/fleet/prepare")[2].decode("utf-8")
    assert LIVE_TYPE in page and SECOND_TYPE in page
    assert both.stop() == 0


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
@pytest.mark.parametrize("named_state", [True, False])
def test_cleans_up(tmp_path, start_bench, sig, named_state):
    releases = _release_dir(tmp_path / "releases")
    args = ["--release-dir", str(releases)]
    if named_state:
        args += ["--state-dir", str(tmp_path / "state")]
    bench = start_bench(args)
    assert os.path.isdir(bench.state)
    if not named_state:
        assert os.path.dirname(bench.state) == str(bench.tmp)
    port = urllib.parse.urlsplit(bench.url).port
    assert bench.stop(sig) == 0
    assert not os.path.exists(bench.state)
    assert os.listdir(bench.tmp) == []
    with pytest.raises(OSError), socket.create_connection(("127.0.0.1", port), timeout=2):
        pass


def test_a_failed_import_removes_the_state_it_made(tmp_path):
    releases = tmp_path / "releases"
    tag_dir = releases / TAG
    tag_dir.mkdir(parents=True)
    (tag_dir / ("skypane-%s.bin" % TAG)).write_bytes(build_image(TAG))
    (tag_dir / "release.json").write_text("{")
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    env = child_env()
    env["TMPDIR"] = str(scratch)
    result = subprocess.run(
        [sys.executable, LAUNCHER, "--release-dir", str(releases)],
        capture_output=True, text=True, env=env, timeout=120)
    assert result.returncode == 1
    assert "sp_session" not in result.stdout + result.stderr
    assert os.listdir(scratch) == []
