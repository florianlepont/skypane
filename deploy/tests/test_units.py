# SPDX-License-Identifier: AGPL-3.0-only
"""deploy/tests/test_units.py -- systemd unit hardening + release-layout
paths. Enforces the shared hardening directive table and the measured
offline exposure scores.
"""

import configparser
import shlex
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from server import history_db  # noqa: E402

_DEPLOY = _REPO_ROOT / "deploy"

_UNITS = [
    "skypane-byos.service",
    "skypane-companion.service",
    "skypane-poll.service",
    "skypane-backup.service",
    "skypane-history-maintenance.service",
]

# The directive set every one of the four units must carry. Values are
# compared as strings after configparser's own whitespace handling.
_COMMON_DIRECTIVES = {
    "CapabilityBoundingSet": "",
    "AmbientCapabilities": "",
    "PrivateDevices": "true",
    "DevicePolicy": "closed",
    "ProtectKernelTunables": "true",
    "ProtectKernelModules": "true",
    "ProtectKernelLogs": "true",
    "ProtectControlGroups": "true",
    "ProtectClock": "true",
    "ProtectHostname": "true",
    "ProtectProc": "invisible",
    "ProcSubset": "pid",
    "RestrictNamespaces": "true",
    "RestrictRealtime": "true",
    "RestrictSUIDSGID": "true",
    "LockPersonality": "true",
    "SystemCallArchitectures": "native",
    "MemoryDenyWriteExecute": "true",
    "SystemCallFilter": "@system-service",
    "SystemCallErrorNumber": "EPERM",
    "UMask": "0027",
    "NoNewPrivileges": "true",
    "PrivateTmp": "true",
    "ProtectSystem": "strict",
    "ProtectHome": "true",
}


def _parse_unit(name):
    """Parse a systemd unit file with configparser.

    strict=False allows the repeated [Service]-adjacent comment-only
    lines systemd unit files carry; interpolation=None so a literal '%'
    or '$' in an ExecStart line is never treated as configparser's own
    interpolation syntax.
    """
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    # systemd keys are case-sensitive (SystemCallFilter != systemcallfilter);
    # configparser lower-cases keys by default.
    cp.optionxform = str
    cp.read(_DEPLOY / name)
    return cp


def _execstart_full_command(name):
    """Join a (possibly backslash-continued) ExecStart= value into one line."""
    text = (_DEPLOY / name).read_text()
    lines = text.splitlines()
    out = []
    capture = False
    for line in lines:
        if line.startswith("ExecStart="):
            capture = True
            out.append(line[len("ExecStart="):])
            if not line.rstrip().endswith("\\"):
                break
            continue
        if capture:
            out.append(line.strip())
            if not line.rstrip().endswith("\\"):
                break
    joined = " ".join(part.rstrip("\\").strip() for part in out)
    return joined


@pytest.mark.parametrize("unit", _UNITS)
def test_common_directive_set_present(unit):
    cp = _parse_unit(unit)
    service = cp["Service"]
    for key, expected in _COMMON_DIRECTIVES.items():
        assert key in service, "%s missing %s" % (unit, key)
        assert service[key] == expected, "%s: %s=%r, expected %r" % (
            unit,
            key,
            service[key],
            expected,
        )


@pytest.mark.parametrize(
    "unit,expected",
    [
        ("skypane-byos.service", "AF_INET AF_INET6 AF_UNIX"),
        ("skypane-companion.service", "AF_INET AF_INET6 AF_UNIX"),
        ("skypane-poll.service", "AF_INET AF_INET6 AF_UNIX"),
        ("skypane-backup.service", "AF_UNIX"),
        ("skypane-history-maintenance.service", "AF_UNIX"),
    ],
)
def test_restrict_address_families(unit, expected):
    cp = _parse_unit(unit)
    assert cp["Service"]["RestrictAddressFamilies"] == expected


def test_poll_unit_has_start_timeout():
    # A oneshot's default start timeout is infinity; without one a stuck
    # cycle (a hung upstream, a stuck lock wait) never gets killed.
    cp = _parse_unit("skypane-poll.service")
    assert cp["Service"]["TimeoutStartSec"] == "90s"


def test_backup_unit_has_private_network():
    cp = _parse_unit("skypane-backup.service")
    assert cp["Service"]["PrivateNetwork"] == "true"


@pytest.mark.parametrize("unit", ["skypane-companion.service", "skypane-poll.service"])
def test_companion_and_poll_have_no_ip_filter(unit):
    text = (_DEPLOY / unit).read_text()
    assert "IPAddressDeny" not in text
    assert "IPAddressAllow" not in text


@pytest.mark.parametrize(
    "unit",
    [
        "skypane-byos.service",
        "skypane-companion.service",
        "skypane-poll.service",
        "skypane-backup.service",
        "skypane-history-maintenance.service",
    ],
)
def test_execstart_uses_release_layout_path(unit):
    cmd = _execstart_full_command(unit)
    assert cmd.startswith("/opt/skypane/venv/bin/python3 /opt/skypane/current/"), (
        "%s ExecStart does not start from /opt/skypane/current/: %s" % (unit, cmd)
    )


def test_companion_binds_loopback_only():
    cmd = _execstart_full_command("skypane-companion.service")
    assert "--bind 127.0.0.1" in cmd


def test_byos_binds_loopback_only_with_ip_filter():
    cmd = _execstart_full_command("skypane-byos.service")
    assert "--bind 127.0.0.1" in cmd
    service = _parse_unit("skypane-byos.service")["Service"]
    assert service["IPAddressDeny"] == "any"
    assert service["IPAddressAllow"] == "localhost"
    # The other variables (port, state dir, sleep) still come from here.
    assert service["EnvironmentFile"] == "/opt/skypane/skypane.env"


def test_byos_gets_no_shared_secret():
    # Enrolment is per-device (devices.json); byos takes no secret, so
    # none can show up in its argv.
    cmd = _execstart_full_command("skypane-byos.service")
    assert "--secret" not in cmd
    assert "SKYPANE_BYOS_SECRET" not in (_DEPLOY / "skypane-byos.service").read_text()
    for line in (_DEPLOY / "skypane.env.example").read_text().splitlines():
        assert not line.startswith("SKYPANE_BYOS_SECRET="), line


def test_companion_and_poll_geofence_uses_release_layout_path():
    for unit in ("skypane-companion.service", "skypane-poll.service"):
        cmd = _execstart_full_command(unit)
        assert "/opt/skypane/current/server/data/runway3.json" in cmd
        assert "/opt/skypane/config/" not in cmd


@pytest.mark.parametrize("unit", ["skypane-companion.service", "skypane-poll.service"])
def test_the_geofence_a_unit_names_loads_from_the_repository_layout(unit):
    """The `--geofence` argument of each unit, with the release root mapped
    to the repository root, names a file the detection module loads."""
    from server.plane import runway_geometry

    argv = shlex.split(_execstart_full_command(unit))
    path = argv[argv.index("--geofence") + 1]
    assert path.startswith("/opt/skypane/current/")
    local = _REPO_ROOT / path[len("/opt/skypane/current/"):]
    assert local.is_file(), local
    assert runway_geometry.load_geofence(str(local)) == runway_geometry.load_geofence()


def test_no_unit_references_the_old_config_directory():
    for unit in _UNITS:
        text = (_DEPLOY / unit).read_text()
        assert "/opt/skypane/config/" not in text


def test_backup_service_shape():
    cp = _parse_unit("skypane-backup.service")
    service = cp["Service"]
    assert service["Type"] == "oneshot"
    assert service["User"] == "skypane"
    assert service["Group"] == "skypane"
    read_write = service["ReadWritePaths"].split()
    assert "/opt/skypane/state" in read_write
    assert "/var/lib/skypane-backup/archives" in read_write
    assert "Install" not in cp
    cmd = _execstart_full_command("skypane-backup.service")
    assert "--state-dir /opt/skypane/state" in cmd
    assert "--archive-dir /var/lib/skypane-backup/archives" in cmd
    assert "--keep 14" in cmd


def test_backup_timer_shape():
    cp = _parse_unit("skypane-backup.timer")
    timer = cp["Timer"]
    assert timer["OnCalendar"] == "*-*-* 03:15:00 UTC"
    assert timer["Persistent"] == "true"
    assert timer["RandomizedDelaySec"] == "10m"
    assert timer["Unit"] == "skypane-backup.service"
    assert cp["Install"]["WantedBy"] == "timers.target"


def test_history_maintenance_service_shape():
    cp = _parse_unit("skypane-history-maintenance.service")
    service = cp["Service"]
    assert service["Type"] == "oneshot"
    assert service["User"] == "skypane"
    assert service["Group"] == "skypane"
    assert service["PrivateNetwork"] == "true"
    assert service["TimeoutStartSec"] == "900"
    assert service["ReadWritePaths"] == "/opt/skypane/state"
    assert cp["Unit"]["After"] == "skypane-backup.service"
    assert "Install" not in cp
    assert _execstart_full_command("skypane-history-maintenance.service") == (
        "/opt/skypane/venv/bin/python3 /opt/skypane/current/server/history_maintenance.py"
        " --state-dir /opt/skypane/state"
    )


def test_history_maintenance_timer_shape():
    cp = _parse_unit("skypane-history-maintenance.timer")
    timer = cp["Timer"]
    assert timer["OnCalendar"] == "*-*-* 04:00:00 UTC"
    assert timer["Persistent"] == "true"
    assert timer["RandomizedDelaySec"] == "10m"
    assert timer["Unit"] == "skypane-history-maintenance.service"
    assert cp["Install"]["WantedBy"] == "timers.target"


def _release_argv(unit_name, state_dir):
    """The unit's own ExecStart with the production paths mapped to this
    checkout, the test interpreter and a scratch state directory."""
    command = _execstart_full_command(unit_name)
    command = command.replace("/opt/skypane/venv/bin/python3", shlex.quote(sys.executable))
    command = command.replace("/opt/skypane/current", shlex.quote(str(_REPO_ROOT)))
    command = command.replace("/opt/skypane/state", shlex.quote(str(state_dir)))
    return shlex.split(command)


def _seed_old_readings(state_dir, device_id):
    """A frame whose history holds readings far older than the raw horizon
    and one fresh reading."""
    directory = state_dir / "devices" / device_id
    directory.mkdir(parents=True)
    now = datetime.now(timezone.utc)
    old = now - timedelta(days=200)
    conn = history_db.connect(str(directory))
    for minutes in (0, 20, 40):
        conn.execute(
            "INSERT INTO device_health (ts, battery_mv) VALUES (?, ?)",
            ((old + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S+00:00"), 3900),
        )
    conn.execute(
        "INSERT INTO device_health (ts, battery_mv) VALUES (?, ?)",
        (now.strftime("%Y-%m-%dT%H:%M:%S+00:00"), 3800),
    )
    conn.commit()
    conn.close()
    return directory / "history.db"


def test_history_maintenance_real_execstart_rolls_up_a_seeded_frame(tmp_path):
    history = _seed_old_readings(tmp_path, "d_aaaaaaaa")

    result = subprocess.run(
        _release_argv("skypane-history-maintenance.service", tmp_path),
        cwd=tmp_path, capture_output=True, text=True, timeout=120,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "done files=1 failed=0" in result.stdout
    conn = sqlite3.connect(str(history))
    try:
        raw = conn.execute("SELECT count(*) FROM device_health").fetchone()[0]
        rolled = conn.execute("SELECT sum(row_count) FROM device_health_hourly").fetchone()[0]
    finally:
        conn.close()
    assert (raw, rolled) == (1, 3)


def test_history_maintenance_help_smoke_runs_from_an_unrelated_directory(tmp_path):
    # The command activate.sh runs against a release before the swap.
    result = subprocess.run(
        [sys.executable, str(_REPO_ROOT / "server" / "history_maintenance.py"), "--help"],
        cwd=tmp_path, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "--state-dir" in result.stdout


@pytest.mark.parametrize("unit", _UNITS)
def test_offline_security_score_at_or_under_threshold(unit):
    systemd_analyze = shutil.which("systemd-analyze")
    if systemd_analyze is None:
        pytest.skip("systemd-analyze not on PATH")
    help_text = subprocess.run(
        [systemd_analyze, "security", "--help"], capture_output=True, text=True, timeout=10
    ).stdout
    if "--offline" not in help_text:
        pytest.skip("systemd-analyze security does not support --offline on this host")
    result = subprocess.run(
        [systemd_analyze, "security", "--offline=true", "--threshold=20", str(_DEPLOY / unit)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, (
        "%s exceeded the offline exposure threshold:\n%s" % (unit, result.stdout + result.stderr)
    )


def test_ops_service_shape():
    service = _parse_unit("skypane-ops.service")
    assert service["Unit"]["ConditionPathExists"] == "/etc/skypane/ops-token"
    assert service["Service"]["User"] == "ubuntu"
    # provision.sh makes /opt/skypane root:skypane 0750.
    assert service["Service"]["SupplementaryGroups"] == "skypane"
    assert service["Service"]["LoadCredential"] == "ops-token:/etc/skypane/ops-token"
    cmd = shlex.split(_execstart_full_command("skypane-ops.service"))
    assert cmd[:2] == ["/usr/bin/python3", "/opt/skypane/current/deploy/ops/skypane_ops.py"]
    assert cmd[cmd.index("--bind") + 1] == "127.0.0.1"
    assert cmd[cmd.index("--port") + 1] == "8644"
    assert "EnvironmentFile" not in service["Service"]


def test_ops_service_script_exists_at_its_release_layout_path():
    assert (_REPO_ROOT / "deploy" / "ops" / "skypane_ops.py").is_file()
