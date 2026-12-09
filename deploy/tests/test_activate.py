# SPDX-License-Identifier: AGPL-3.0-only
"""deploy/tests/test_activate.py -- deploy/activate.sh. Runs it as a real
bash subprocess against the fake-root fixtures in conftest.py
(systemctl/curl/caddy/runuser/journalctl/chown stubs on PATH), so the
atomic swap, verification probes, and automatic
rollback are exercised end to end with no VPS and no root. One test per
behavior line in the PLAN's <behavior> block, plus the shared-host
Caddy layout: SkyPane only ever writes its own site file under
/etc/caddy/sites/, never the host Caddyfile.
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest
from skypane_test_support import child_env

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _sites_dir_names(fake_root):
    return {p.name for p in fake_root.sites_dir.iterdir()}


def _companion_unit_path(release_dir):
    return release_dir / "deploy" / "skypane-companion.service"


def _add_firmware_releases(incoming, *tags):
    """Populate <incoming>/firmware-releases/<tag>/{skypane-<tag>.bin,
    release.json} the way deploy.sh's own second tar stream would --
    content is irrelevant here since the fake_release fixture's
    server/firmware/cli.py stand-in only logs its own invocation, never
    reads either file (server/firmware/test_firmware_cli.py proves the real
    import behaviour).
    """
    base = incoming / "firmware-releases"
    for tag in tags:
        subdir = base / tag
        subdir.mkdir(parents=True)
        (subdir / f"skypane-{tag}.bin").write_bytes(b"image")
        (subdir / "release.json").write_text("{}")
    return base


def _mark_release(release_dir, marker):
    """Append a unique comment to one unit file so two releases built
    from the same working tree are byte-distinguishable — needed to
    prove a rollback restores the *previous* release's unit file rather
    than coincidentally matching identical content.
    """
    with _companion_unit_path(release_dir).open("a") as f:
        f.write(f"\n# release-marker: {marker}\n")


def test_first_deploy_no_current(fake_root, fake_release, run_activate):
    fake_release("aaaaaaa")
    result = run_activate("aaaaaaa")
    assert result.returncode == 0, result.stderr

    assert fake_root.current_link.is_symlink()
    assert os.readlink(fake_root.current_link) == "releases/aaaaaaa"
    assert (fake_root.unit_dir / "skypane-companion.service").exists()

    log = fake_root.call_log.read_text()
    reload_idx = log.index("systemctl daemon-reload")
    restart_idx = log.index("systemctl restart skypane-byos.service")
    assert reload_idx < restart_idx, "daemon-reload must precede the first restart"

    site_text = fake_root.site_file.read_text()
    assert "pub.example.org {" in site_text
    assert "cfg.example.org {" in site_text
    assert "Strict-Transport-Security" in site_text
    assert (fake_root.site_file.stat().st_mode & 0o777) == 0o644
    assert fake_root.caddyfile.read_text() == fake_root.host_caddyfile_text

    assert (fake_root.backup_gate_dir / "backup_gate.py").exists()
    assert any(
        line.startswith("systemctl enable") and "skypane-backup.timer" in line
        for line in log.splitlines()
    )

    assert not fake_root.pwned_marker.exists()


def test_retired_password_variables_in_the_env_file_are_ignored(
        fake_root, fake_release, run_activate):
    with open(fake_root.env_file, "a") as fh:
        fh.write("SKYPANE_COMPANION_PASSWORD=retired-shared-password\n")
        fh.write("SKYPANE_LEGACY_PASSWORD_LOGIN=0\n")
    fake_release("aaaaaab")
    result = run_activate("aaaaaab")
    assert result.returncode == 0, result.stderr
    assert os.readlink(fake_root.current_link) == "releases/aaaaaab"
    assert "retired-shared-password" not in result.stdout + result.stderr


def test_second_deploy_keeps_previous_release(fake_root, fake_release, run_activate):
    fake_release("1111111")
    r1 = run_activate("1111111")
    assert r1.returncode == 0, r1.stderr

    fake_release("2222222")
    r2 = run_activate("2222222")
    assert r2.returncode == 0, r2.stderr

    assert (fake_root.releases / "1111111").is_dir()
    assert os.readlink(fake_root.current_link) == "releases/2222222"


def test_rollback_on_inactive_unit(fake_root, fake_release, run_activate):
    rel1 = fake_release("3333333")
    _mark_release(rel1, "3333333")
    r1 = run_activate("3333333")
    assert r1.returncode == 0, r1.stderr

    rel2 = fake_release("4444444")
    _mark_release(rel2, "4444444")
    r2 = run_activate(
        "4444444", FAKE_INACTIVE="skypane-companion.service", PROBE_TIMEOUT_S="1"
    )
    assert r2.returncode != 0

    assert os.readlink(fake_root.current_link) == "releases/3333333"

    installed = (fake_root.unit_dir / "skypane-companion.service").read_text()
    assert "release-marker: 3333333" in installed
    assert "release-marker: 4444444" not in installed

    log = fake_root.call_log.read_text()
    assert any(
        line.startswith("journalctl") and "skypane-companion.service" in line
        for line in log.splitlines()
    )
    assert "unit:skypane-companion.service" in r2.stderr


def test_rollback_on_http_probe_failure_and_missing_hsts(fake_root, fake_release, run_activate):
    fake_release("5555555")
    assert run_activate("5555555").returncode == 0

    fake_release("6666666")
    r_http = run_activate(
        "6666666", FAKE_HTTP_CODES="companion_login=502", PROBE_TIMEOUT_S="1"
    )
    assert r_http.returncode != 0
    assert os.readlink(fake_root.current_link) == "releases/5555555"

    fake_release("7777777")
    r_hsts = run_activate("7777777", FAKE_NO_HSTS="1", PROBE_TIMEOUT_S="1")
    assert r_hsts.returncode != 0
    assert os.readlink(fake_root.current_link) == "releases/5555555"


def test_probe_fails_and_rolls_back_when_the_device_server_cannot_read_fleet_db(
    fake_root, fake_release, run_activate
):
    # Every HTTP stub still answers the codes the probe expects (401 for the
    # unauthenticated display request), yet the new release's device server
    # cannot read fleet.db and would refuse every frame.
    fake_release("c1ee001")
    assert run_activate("c1ee001").returncode == 0
    start = len(fake_root.call_log.read_text().splitlines())

    fake_release("c1ee002")
    r2 = run_activate(
        "c1ee002",
        FAKE_FLEET_CHECK_RC="1",
        FAKE_FLEET_CHECK_LINE="fleet.db fault FleetDbTooNew",
        PROBE_TIMEOUT_S="2",
    )

    assert r2.returncode == 1, r2.stderr
    assert "probe failed: fleet:fleet.db fault FleetDbTooNew" in r2.stderr
    assert os.readlink(fake_root.current_link) == "releases/c1ee001"
    after = fake_root.call_log.read_text().splitlines()[start:]
    restarts = [ln for ln in after if ln == "systemctl restart skypane-byos.service"]
    assert len(restarts) == 2, "one forward restart and one rollback restart"


def _failed_second_deploy(fake_root, fake_release, run_activate, **overrides):
    """Deploy a first release, then a second whose fleet check fails; return
    the second deploy's result and the first release's `current` target."""
    fake_release("c1ee011")
    assert run_activate("c1ee011").returncode == 0
    previous = os.readlink(fake_root.current_link)
    fake_release("c1ee012")
    result = run_activate(
        "c1ee012", FAKE_FLEET_CHECK_RC="1", FAKE_FLEET_CHECK_LINE="fleet.db fault FleetDbTooNew",
        PROBE_TIMEOUT_S="2", **overrides,
    )
    assert result.returncode == 1, result.stderr
    assert os.readlink(fake_root.current_link) == previous
    return result, previous


def test_a_rollback_says_when_fleet_db_is_newer_than_the_previous_release(
    fake_root, fake_release, run_activate
):
    result, previous = _failed_second_deploy(
        fake_root, fake_release, run_activate,
        FAKE_REPORT_LINE="fleet.db newer current=99 target=5 pending=0",
    )
    assert "fleet.db is newer than %s" % previous in result.stderr
    assert "refuses every frame until fleet.db is restored from the nightly backup" in result.stderr
    assert "deploy/README.md" in result.stderr


def test_a_rollback_stays_quiet_when_fleet_db_is_current_for_the_previous_release(
    fake_root, fake_release, run_activate
):
    result, _ = _failed_second_deploy(fake_root, fake_release, run_activate)
    assert "newer" not in result.stderr
    assert "could not check" not in result.stderr


def test_a_rollback_says_when_the_newer_database_check_could_not_be_made(
    fake_root, fake_release, run_activate
):
    result, previous = _failed_second_deploy(
        fake_root, fake_release, run_activate, FAKE_REPORT_LINE="", FAKE_REPORT_RC="2",
    )
    assert "could not check whether fleet.db is newer than %s" % previous in result.stderr


def _logged_argv(fake_root, marker):
    """The argv after `--` of the one logged runuser call that holds marker."""
    lines = [
        ln for ln in fake_root.call_log.read_text().splitlines()
        if ln.startswith("runuser -u skypane -- ") and marker in ln
    ]
    assert len(lines) == 1, lines
    return lines[0][len("runuser -u skypane -- "):].split(" ")


def _deploy_and_log(fake_root, fake_release, run_activate):
    fake_release("c1ee021")
    result = run_activate("c1ee021")
    assert result.returncode == 0, result.stderr


def _migrate_fleet_db(state_dir):
    from server import fleet_migrate

    with contextlib.redirect_stdout(io.StringIO()):
        assert fleet_migrate.main(["--state-dir", str(state_dir), "--owner-email", "owner@example.org"]) == 0


def _stamp_fleet_db_newer(state_dir):
    conn = sqlite3.connect(str(state_dir / "fleet.db"))
    try:
        conn.execute("PRAGMA user_version = 99")
    finally:
        conn.close()


def _run_real_check_argv(fake_root):
    """The fleet check argv activate.sh logged, with only the interpreter and
    the release path of byos_server.py mapped to this checkout's real ones."""
    argv = _logged_argv(fake_root, "byos_server.py --check-fleet")
    assert argv[0] == str(fake_root.venv_dir / "bin" / "python3")
    assert argv[1] == str(fake_root.current_link / "stub-server" / "byos_server.py")
    assert argv[2:] == ["--check-fleet", "--state-dir", str(fake_root.state_dir)]
    argv[0] = sys.executable
    argv[1] = str(_REPO_ROOT / "stub-server" / "byos_server.py")
    return subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False)


def test_the_fleet_check_argv_activate_logs_passes_on_a_migrated_fleet_db(
    fake_root, fake_release, run_activate
):
    _deploy_and_log(fake_root, fake_release, run_activate)
    _migrate_fleet_db(fake_root.state_dir)
    result = _run_real_check_argv(fake_root)
    assert (result.returncode, result.stdout) == (0, "fleet.db ok\n")


def test_the_fleet_check_argv_activate_logs_fails_on_a_newer_fleet_db(
    fake_root, fake_release, run_activate
):
    _deploy_and_log(fake_root, fake_release, run_activate)
    _migrate_fleet_db(fake_root.state_dir)
    _stamp_fleet_db_newer(fake_root.state_dir)
    result = _run_real_check_argv(fake_root)
    assert (result.returncode, result.stdout) == (1, "fleet.db fault FleetDbTooNew\n")


def test_the_report_argv_activate_runs_after_a_rollback_sees_a_newer_fleet_db(
    fake_root, fake_release, run_activate
):
    _failed_second_deploy(fake_root, fake_release, run_activate)
    argv = _logged_argv(fake_root, "-m server.sqlite_migrations report")
    assert argv[0] == str(fake_root.venv_dir / "bin" / "python3")
    assert argv[1:] == ["-m", "server.sqlite_migrations", "report", "--state-dir", str(fake_root.state_dir)]
    _migrate_fleet_db(fake_root.state_dir)
    _stamp_fleet_db_newer(fake_root.state_dir)
    argv[0] = sys.executable
    result = subprocess.run(argv, cwd=_REPO_ROOT, capture_output=True, text=True, timeout=60, check=False)
    assert result.stdout.splitlines()[0].startswith("fleet.db newer ")


def test_caddy_validate_failure_blocks_swap(fake_root, fake_release, run_activate):
    fake_release("8888888")
    r = run_activate("8888888", FAKE_CADDY_RC="1")
    assert r.returncode != 0
    assert not fake_root.current_link.exists()
    assert fake_root.caddyfile.read_text() == fake_root.host_caddyfile_text
    # No site file existed before, so the rejected one is removed, not kept.
    assert not fake_root.site_file.exists()
    assert _sites_dir_names(fake_root) <= {".skypane.caddy.prev"}
    assert "systemctl reload caddy" not in fake_root.call_log.read_text()


def test_smoke_check_failure_blocks_swap(fake_root, fake_release, run_activate):
    fake_release("9999999")
    r = run_activate("9999999", FAKE_SMOKE_RC="1")
    assert r.returncode != 0
    assert not fake_root.current_link.exists()


def test_failure_with_no_previous_release(fake_root, fake_release, run_activate):
    fake_release("aaaaaa1")
    r = run_activate(
        "aaaaaa1", FAKE_INACTIVE="skypane-companion.service", PROBE_TIMEOUT_S="1"
    )
    assert r.returncode != 0
    assert "no previous release" in r.stderr
    # The swap already happened before probing -- with no earlier release
    # to fall back to, there is nothing to swap back to, so `current`
    # legitimately still points at this first, failing release.
    assert os.readlink(fake_root.current_link) == "releases/aaaaaa1"


def test_prune_keeps_current_and_previous_and_removes_stale_incoming(
    fake_root, fake_release, run_activate
):
    fake_release("eee0001")
    assert run_activate("eee0001").returncode == 0

    old_shas = [f"dead00{i}" for i in range(7)]
    for i, sha in enumerate(old_shas):
        d = fake_root.releases / sha
        d.mkdir()
        (d / "marker").write_text(sha)
        ts = time.time() - (100 - i)
        os.utime(d, (ts, ts))

    stale_incoming = fake_root.releases / ".incoming-stalestale"
    stale_incoming.mkdir()

    fake_release("cafe001")
    r = run_activate("cafe001", KEEP_RELEASES="5")
    assert r.returncode == 0, r.stderr

    remaining = {
        p.name
        for p in fake_root.releases.iterdir()
        if p.is_dir() and not p.name.startswith(".incoming-")
    }
    assert len(remaining) == 5
    assert "cafe001" in remaining
    assert "eee0001" in remaining
    assert not stale_incoming.exists()


def test_redeploy_same_sha_restarts_and_probes_only(fake_root, fake_release, run_activate):
    fake_release("beef001")
    r1 = run_activate("beef001")
    assert r1.returncode == 0, r1.stderr

    log_before = fake_root.call_log.read_text()

    fake_release("beef001")
    r2 = run_activate("beef001")
    assert r2.returncode == 0, r2.stderr

    new_log = fake_root.call_log.read_text()[len(log_before):]
    assert "systemctl daemon-reload" not in new_log
    assert "systemctl enable" not in new_log
    assert "systemctl restart skypane-byos.service" in new_log
    assert os.readlink(fake_root.current_link) == "releases/beef001"


def test_invalid_host_or_port_fails_before_any_change(fake_root, fake_release, run_activate):
    fake_release("dead111")

    fake_root.env_file.write_text(
        "SKYPANE_PUBLIC_HOST=x;rm\n"
        "SKYPANE_COMPANION_HOST=cfg.example.org\n"
        "SKYPANE_BYOS_PORT=8642\n"
        "SKYPANE_COMPANION_PORT=8643\n"
    )
    r = run_activate("dead111")
    assert r.returncode != 0
    assert not fake_root.current_link.exists()
    assert not (fake_root.releases / "dead111").exists()

    fake_root.env_file.write_text(
        "SKYPANE_PUBLIC_HOST=pub.example.org\n"
        "SKYPANE_COMPANION_HOST=cfg.example.org\n"
        "SKYPANE_BYOS_PORT=notaport\n"
        "SKYPANE_COMPANION_PORT=8643\n"
    )
    r2 = run_activate("dead111")
    assert r2.returncode != 0
    assert not fake_root.current_link.exists()
    assert not (fake_root.releases / "dead111").exists()


def test_missing_prerequisites_fails_before_any_change(fake_root, fake_release, run_activate):
    fake_release("cafe111")

    missing_env = fake_root.path / "no-such-env"
    r = run_activate("cafe111", ENV_FILE=str(missing_env))
    assert r.returncode != 0
    assert "provision.sh" in r.stderr
    assert not fake_root.current_link.exists()
    assert not (fake_root.releases / "cafe111").exists()

    shutil.rmtree(fake_root.backup_root / "archives")
    r2 = run_activate("cafe111")
    assert r2.returncode != 0
    assert "provision.sh" in r2.stderr
    assert not fake_root.current_link.exists()
    assert not (fake_root.releases / "cafe111").exists()


def test_requirements_hash_gates_pip_install(fake_root, fake_release, run_activate):
    fake_release("face001")
    r = run_activate("face001")
    assert r.returncode == 0, r.stderr

    log = fake_root.call_log.read_text()
    assert log.count("pip install") == 1

    hash_file = fake_root.venv_dir / ".requirements.sha256"
    assert hash_file.exists()
    expected_hash = hashlib.sha256(
        (fake_root.releases / "face001" / "server" / "requirements.txt").read_bytes()
    ).hexdigest()
    assert hash_file.read_text().strip() == expected_hash

    fake_release("face002")
    r2 = run_activate("face002")
    assert r2.returncode == 0, r2.stderr

    log2 = fake_root.call_log.read_text()
    assert log2.count("pip install") == 1  # unchanged requirements content -> same hash -> not re-run


# --- Shared host Caddyfile: SkyPane owns only sites/skypane.caddy. ---


def test_host_caddyfile_byte_identical_after_deploy_and_rollback(
    fake_root, fake_release, run_activate
):
    host_bytes = fake_root.caddyfile.read_bytes()

    fake_release("a1a1a1a")
    assert run_activate("a1a1a1a").returncode == 0
    assert fake_root.caddyfile.read_bytes() == host_bytes
    first_site = fake_root.site_file.read_text()

    # Change the rendered output so the second deploy really replaces the
    # site file and the rollback has something to restore.
    fake_root.env_file.write_text(
        fake_root.env_file.read_text().replace("pub.example.org", "pub2.example.org")
    )
    fake_release("b2b2b2b")
    r = run_activate("b2b2b2b", FAKE_INACTIVE="skypane-byos.service", PROBE_TIMEOUT_S="1")
    assert r.returncode != 0
    assert os.readlink(fake_root.current_link) == "releases/a1a1a1a"

    assert fake_root.caddyfile.read_bytes() == host_bytes
    assert fake_root.site_file.read_text() == first_site
    log = fake_root.call_log.read_text().splitlines()
    assert sum(1 for ln in log if ln == "systemctl reload caddy") == 3


def test_validate_runs_against_the_host_caddyfile(fake_root, fake_release, run_activate):
    fake_release("c3c3c3c")
    assert run_activate("c3c3c3c").returncode == 0
    validate_lines = [
        ln for ln in fake_root.call_log.read_text().splitlines()
        if ln.startswith("caddy validate")
    ]
    assert validate_lines == [
        f"caddy validate --config {fake_root.caddyfile} --adapter caddyfile"
    ]


def test_missing_import_line_fails_before_any_change(fake_root, fake_release, run_activate):
    no_import = fake_root.host_caddyfile_text.replace("import sites/*.caddy\n", "")
    fake_root.caddyfile.write_text(no_import)
    fake_release("d4d4d4d")

    r = run_activate("d4d4d4d")
    assert r.returncode != 0
    assert "import sites/*.caddy" in r.stderr
    assert "deploy/README.md" in r.stderr
    assert not fake_root.current_link.exists()
    assert not (fake_root.releases / "d4d4d4d").exists()
    assert _sites_dir_names(fake_root) == set()
    assert fake_root.caddyfile.read_text() == no_import
    assert "caddy" not in fake_root.call_log.read_text()


def test_commented_or_indented_import_lines(fake_root, fake_release, run_activate):
    fake_release("d5d5d5d")
    fake_root.caddyfile.write_text("# import sites/*.caddy\n")
    assert run_activate("d5d5d5d").returncode != 0
    assert not (fake_root.releases / "d5d5d5d").exists()

    fake_root.caddyfile.write_text("x {\n}\n  import /etc/caddy/sites/*.caddy\n")
    assert run_activate("d5d5d5d").returncode == 0


def test_missing_host_caddyfile_or_sites_dir_fails_before_any_change(
    fake_root, fake_release, run_activate
):
    fake_release("d6d6d6d")
    r = run_activate("d6d6d6d", CADDYFILE=str(fake_root.caddy_dir / "absent"))
    assert r.returncode != 0
    assert "import sites/*.caddy" in r.stderr
    assert not (fake_root.releases / "d6d6d6d").exists()

    r2 = run_activate("d6d6d6d", CADDY_SITES_DIR=str(fake_root.caddy_dir / "no-sites"))
    assert r2.returncode != 0
    assert "provision.sh" in r2.stderr
    assert not (fake_root.releases / "d6d6d6d").exists()
    assert not (fake_root.caddy_dir / "no-sites").exists()


def test_validate_failure_restores_previous_site_file(fake_root, fake_release, run_activate):
    fake_release("e7e7e7e")
    assert run_activate("e7e7e7e").returncode == 0
    previous_site = fake_root.site_file.read_bytes()
    log_before = fake_root.call_log.read_text()

    fake_root.env_file.write_text(
        fake_root.env_file.read_text().replace("cfg.example.org", "cfg2.example.org")
    )
    fake_release("f8f8f8f")
    r = run_activate("f8f8f8f", FAKE_CADDY_RC="1")
    assert r.returncode != 0
    assert "validation failed" in r.stderr

    assert os.readlink(fake_root.current_link) == "releases/e7e7e7e"
    assert fake_root.site_file.read_bytes() == previous_site
    assert fake_root.caddyfile.read_text() == fake_root.host_caddyfile_text
    assert not (fake_root.sites_dir / ".skypane.caddy.new").exists()
    new_log = fake_root.call_log.read_text()[len(log_before):]
    assert "systemctl reload caddy" not in new_log
    assert "systemctl restart" not in new_log


def test_first_deploy_without_previous_site_file(fake_root, fake_release, run_activate):
    assert not fake_root.site_file.exists()
    fake_release("0a0a0a0")
    r = run_activate("0a0a0a0")
    assert r.returncode == 0, r.stderr

    assert fake_root.site_file.exists()
    # Nothing to back up on a first deploy; only the site file itself is
    # in the imported directory afterwards.
    assert _sites_dir_names(fake_root) == {"skypane.caddy"}
    assert "systemctl reload caddy" in fake_root.call_log.read_text()
    assert fake_root.caddyfile.read_text() == fake_root.host_caddyfile_text


def test_unchanged_site_file_skips_caddy_reload(fake_root, fake_release, run_activate):
    fake_release("1b1b1b1")
    assert run_activate("1b1b1b1").returncode == 0
    log_before = fake_root.call_log.read_text()

    fake_release("2c2c2c2")
    assert run_activate("2c2c2c2").returncode == 0
    new_log = fake_root.call_log.read_text()[len(log_before):]
    assert "systemctl reload caddy" not in new_log
    assert "caddy validate" not in new_log


def test_backup_and_staging_names_escape_the_import_glob(fake_root, fake_release, run_activate):
    fake_release("3d3d3d3")
    assert run_activate("3d3d3d3").returncode == 0
    fake_root.env_file.write_text(
        fake_root.env_file.read_text().replace("pub.example.org", "pub3.example.org")
    )
    fake_release("4e4e4e4")
    assert run_activate("4e4e4e4").returncode == 0

    assert fake_root.site_file_prev.exists()
    imported = {p.name for p in fake_root.sites_dir.glob("*.caddy")}
    assert imported == {"skypane.caddy"}


# --- Firmware import (server/firmware/cli.py import-dir) --------------------


def test_firmware_state_directory_created_mode_0750(fake_root, fake_release, run_activate):
    fake_release("f00d001")
    r = run_activate("f00d001")
    assert r.returncode == 0, r.stderr

    firmware_dir = fake_root.state_dir / "firmware"
    assert firmware_dir.is_dir()
    assert (firmware_dir.stat().st_mode & 0o777) == 0o750


def test_firmware_import_runs_before_swap_when_present(fake_root, fake_release, run_activate):
    # A prior release is already `current` -- otherwise there would be
    # no swap for the import to run "before", and moving the import
    # after `mv -T` would pass this test just as well as running it
    # before (both read the same nonexistent `current`).
    fake_release("f00d001")
    r0 = run_activate("f00d001")
    assert r0.returncode == 0, r0.stderr
    assert os.readlink(fake_root.current_link) == "releases/f00d001"

    # This run's own log lines start after the first deploy's -- the
    # first deploy's "systemctl restart" line would otherwise precede
    # the second deploy's "firmware_cli import-dir" line by sheer
    # accident of the two runs' call order, defeating the ordering
    # check below.
    lines_before_second_deploy = len(fake_root.call_log.read_text().splitlines())

    incoming = fake_release("f00d002")
    _add_firmware_releases(incoming, "fw-v1.0.0")

    r = run_activate("f00d002")
    assert r.returncode == 0, r.stderr

    log_lines = fake_root.call_log.read_text().splitlines()[lines_before_second_deploy:]
    import_idx = next(i for i, ln in enumerate(log_lines) if (ln.startswith("firmware_cli ") and " import-dir " in ln))
    restart_idx = next(
        i for i, ln in enumerate(log_lines) if ln == "systemctl restart skypane-byos.service"
    )
    assert import_idx < restart_idx, "firmware import must run before the post-swap restart"

    import_line = log_lines[import_idx]
    assert "entries=fw-v1.0.0" in import_line
    assert "--state-dir" in import_line
    assert str(fake_root.state_dir) in import_line

    # `current` still pointed at the *previous* release when import-dir
    # ran -- proof the import precedes the `current` swap itself, not
    # only the later `systemctl restart` (moving the import after
    # `mv -T` would still pass the ordering check above, since the
    # restart happens after the swap either way, but this line would
    # then read "releases/f00d002").
    assert "current=releases/f00d001" in import_line, (
        "firmware import must run before the current symlink is swapped: %r" % (import_line,))

    # The per-deploy firmware staging directory is a temp path outside
    # the release tree, and does not outlive this run.
    release_dir = fake_root.releases / "f00d002"
    assert not (release_dir / "firmware-releases").exists()
    assert not any(p.name.startswith(".firmware-") for p in fake_root.releases.iterdir())


def test_no_firmware_releases_directory_skips_import(fake_root, fake_release, run_activate):
    fake_release("f00d003")  # no firmware-releases/ added

    r = run_activate("f00d003")
    assert r.returncode == 0, r.stderr
    assert "firmware_cli" not in fake_root.call_log.read_text()
    assert "no firmware-releases directory staged" in r.stdout


def test_same_sha_redeploy_imports_freshly_streamed_firmware(fake_root, fake_release, run_activate):
    """A re-run of the ci.yml dispatch job for a sha that is already
    staged (the normal tag-push -> release-workflow -> dispatched-deploy
    flow, since the push to main already deployed this sha once) must
    still import whatever firmware-releases/ this run's own incoming
    stream carried -- not silently discard it because the release tree
    itself was already on disk.
    """
    fake_release("f00d006")
    r1 = run_activate("f00d006")
    assert r1.returncode == 0, r1.stderr
    assert os.readlink(fake_root.current_link) == "releases/f00d006"

    # Re-deploy the SAME sha. The release tree is already staged, but
    # this run's incoming stream carries a firmware release the first
    # deploy never saw.
    incoming = fake_release("f00d006")
    _add_firmware_releases(incoming, "fw-v1.0.0")
    r2 = run_activate("f00d006")
    assert r2.returncode == 0, r2.stderr

    log = fake_root.call_log.read_text()
    import_lines = [ln for ln in log.splitlines() if (ln.startswith("firmware_cli ") and " import-dir " in ln)]
    assert import_lines, "a same-sha redeploy that streamed new firmware must still import it"
    assert "entries=fw-v1.0.0" in import_lines[-1]
    assert not any(p.name.startswith(".firmware-") for p in fake_root.releases.iterdir())


def test_firmware_import_failure_blocks_swap_previous_release_still_current(
    fake_root, fake_release, run_activate
):
    fake_release("f00d004")
    r1 = run_activate("f00d004")
    assert r1.returncode == 0, r1.stderr

    incoming = fake_release("f00d005")
    _add_firmware_releases(incoming, "fw-v1.0.0")
    r2 = run_activate("f00d005", FAKE_FIRMWARE_IMPORT_RC="1")
    assert r2.returncode != 0
    assert "firmware import failed" in r2.stderr

    assert os.readlink(fake_root.current_link) == "releases/f00d004"


# ---- fleet database backup and migration ------------------------------


def _migration_lines(fake_root, start=0):
    lines = fake_root.call_log.read_text().splitlines()[start:]
    return lines, [ln for ln in lines if ln.startswith("fleet_migrate ") and "--help" not in ln]


def _deploy_first_release(fake_root, fake_release, run_activate, sha="b0a7001"):
    fake_release(sha)
    r = run_activate(sha)
    assert r.returncode == 0, r.stderr
    return len(fake_root.call_log.read_text().splitlines())


def _drop_email_from_env(fake_root):
    kept = [
        ln for ln in fake_root.env_file.read_text().splitlines(keepends=True)
        if not ln.startswith("SKYPANE_BOOTSTRAP_ADMIN_EMAIL=")
    ]
    fake_root.env_file.write_text("".join(kept))


def test_backup_dry_run_and_migrate_run_in_order_before_swap(fake_root, fake_release, run_activate):
    start = _deploy_first_release(fake_root, fake_release, run_activate)
    fake_release("b0a7002")
    r = run_activate("b0a7002")
    assert r.returncode == 0, r.stderr

    lines, migrations = _migration_lines(fake_root, start)
    backup_idx = next(i for i, ln in enumerate(lines) if "skypane_backup.py" in ln and ln.startswith("runuser "))
    dry_idx = next(i for i, ln in enumerate(lines) if ln.startswith("fleet_migrate ") and "--dry-run" in ln)
    mig_idx = next(
        i for i, ln in enumerate(lines)
        if ln.startswith("fleet_migrate ") and "--dry-run" not in ln and "--help" not in ln
    )
    assert backup_idx < dry_idx < mig_idx
    assert "--archive-dir %s" % (fake_root.backup_root / "archives") in lines[backup_idx]
    assert "--keep 14" in lines[backup_idx]
    for line in migrations:
        assert "--owner-email owner@example.org" in line
        assert "--state-dir %s" % fake_root.state_dir in line
        assert "current=releases/b0a7001" in line
    assert "--dry-run" in lines[dry_idx]
    assert "--dry-run" not in lines[mig_idx]


def test_owner_email_omitted_when_variable_unset(fake_root, fake_release, run_activate):
    _drop_email_from_env(fake_root)
    fake_release("b0a7003")
    r = run_activate("b0a7003")
    assert r.returncode == 0, r.stderr
    _, migrations = _migration_lines(fake_root)
    assert len(migrations) == 2
    assert all("--owner-email" not in ln for ln in migrations)


def test_empty_owner_email_is_omitted(fake_root, fake_release, run_activate):
    with open(fake_root.env_file, "a") as fh:
        fh.write("SKYPANE_BOOTSTRAP_ADMIN_EMAIL=\n")
    fake_release("b0a7004")
    r = run_activate("b0a7004")
    assert r.returncode == 0, r.stderr
    _, migrations = _migration_lines(fake_root)
    assert all("--owner-email" not in ln for ln in migrations)


def test_invalid_owner_email_fails_before_any_change(fake_root, fake_release, run_activate):
    start = _deploy_first_release(fake_root, fake_release, run_activate)
    with open(fake_root.env_file, "a") as fh:
        fh.write("SKYPANE_BOOTSTRAP_ADMIN_EMAIL=a@b.org;touch${IFS}x\n")
    incoming = fake_release("b0a7005")
    r = run_activate("b0a7005")
    assert r.returncode != 0
    assert "SKYPANE_BOOTSTRAP_ADMIN_EMAIL" in r.stderr
    assert incoming.is_dir()
    assert not (fake_root.releases / "b0a7005").exists()
    assert os.readlink(fake_root.current_link) == "releases/b0a7001"
    assert _migration_lines(fake_root, start)[1] == []


def test_backup_failure_blocks_migration_and_swap(fake_root, fake_release, run_activate):
    start = _deploy_first_release(fake_root, fake_release, run_activate)
    archives_before = sorted(os.listdir(fake_root.backup_root / "archives"))
    (fake_root.state_dir / "fleet.db").write_bytes(b"this is not a sqlite database" * 100)
    fake_release("b0a7006")
    r = run_activate("b0a7006")
    assert r.returncode != 0
    assert "pre-migration backup failed" in r.stderr
    assert _migration_lines(fake_root, start)[1] == []
    assert os.readlink(fake_root.current_link) == "releases/b0a7001"
    assert sorted(os.listdir(fake_root.backup_root / "archives")) == archives_before


def test_dry_run_failure_blocks_real_migration(fake_root, fake_release, run_activate):
    start = _deploy_first_release(fake_root, fake_release, run_activate)
    fake_release("b0a7007")
    r = run_activate("b0a7007", FAKE_FLEET_MIGRATE_DRYRUN_RC="1")
    assert r.returncode != 0
    assert "fleet migration dry-run failed" in r.stderr
    assert "Action requise" not in r.stderr
    _, migrations = _migration_lines(fake_root, start)
    assert len(migrations) == 1 and "--dry-run" in migrations[0]
    assert os.readlink(fake_root.current_link) == "releases/b0a7001"


def test_dry_run_exit_2_without_email_tells_owner_in_french(fake_root, fake_release, run_activate):
    _drop_email_from_env(fake_root)
    fake_release("b0a7008")
    r = run_activate("b0a7008", FAKE_FLEET_MIGRATE_DRYRUN_RC="2")
    assert r.returncode != 0
    assert "SKYPANE_BOOTSTRAP_ADMIN_EMAIL" in r.stderr
    assert "Action requise" in r.stderr
    assert not fake_root.current_link.exists()


def test_migration_failure_blocks_swap(fake_root, fake_release, run_activate):
    _deploy_first_release(fake_root, fake_release, run_activate)
    fake_release("b0a7009")
    r = run_activate("b0a7009", FAKE_FLEET_MIGRATE_RC="1")
    assert r.returncode != 0
    assert "fleet migration failed" in r.stderr
    assert os.readlink(fake_root.current_link) == "releases/b0a7001"


# ---- live frame state move --------------------------------------------


def _calls(fake_root, start=0):
    return fake_root.call_log.read_text().splitlines()[start:]


def _stop_lines(lines):
    return [ln for ln in lines if ln.startswith("systemctl stop")]


def test_nothing_pending_stops_no_service_and_moves_nothing(fake_root, fake_release, run_activate):
    start = _deploy_first_release(fake_root, fake_release, run_activate)
    fake_release("b0a7021")
    r = run_activate("b0a7021")
    assert r.returncode == 0, r.stderr
    lines = _calls(fake_root, start)
    assert [ln for ln in lines if ln.startswith("live_frame_migrate")] == [
        "live_frame_migrate check current=releases/b0a7001"]
    assert _stop_lines(lines) == []


def test_pending_move_stops_the_services_and_runs_before_the_swap(fake_root, fake_release, run_activate):
    start = _deploy_first_release(fake_root, fake_release, run_activate)
    fake_release("b0a7022")
    r = run_activate("b0a7022", FAKE_LIVE_CHECK_RC="10")
    assert r.returncode == 0, r.stderr
    lines = _calls(fake_root, start)
    move = next(i for i, ln in enumerate(lines) if ln.startswith("live_frame_migrate move"))
    assert lines[move].endswith("current=releases/b0a7001")
    mig = next(i for i, ln in enumerate(lines)
               if ln.startswith("fleet_migrate ") and "--dry-run" not in ln and "--help" not in ln)
    stop = next(i for i, ln in enumerate(lines) if ln.startswith("systemctl stop"))
    restart = next(i for i, ln in enumerate(lines) if ln.startswith("systemctl restart skypane-byos"))
    assert mig < stop < move < restart
    for unit in ("skypane-byos.service", "skypane-companion.service", "skypane-poll.timer",
                 "skypane-poll.service", "skypane-history-maintenance.service"):
        assert unit in lines[stop]
    assert os.readlink(fake_root.current_link) == "releases/b0a7022"


def test_move_failure_blocks_the_swap_and_starts_the_services_again(fake_root, fake_release, run_activate):
    start = _deploy_first_release(fake_root, fake_release, run_activate)
    fake_release("b0a7023")
    r = run_activate("b0a7023", FAKE_LIVE_CHECK_RC="10", FAKE_LIVE_MOVE_RC="2")
    assert r.returncode != 0
    assert "live frame state move failed" in r.stderr
    assert os.readlink(fake_root.current_link) == "releases/b0a7001"
    lines = _calls(fake_root, start)
    stop = next(i for i, ln in enumerate(lines) if ln.startswith("systemctl stop"))
    started = [i for i, ln in enumerate(lines) if ln.startswith("systemctl start skypane-byos")]
    assert started and started[-1] > stop


def test_a_failing_check_blocks_the_swap_without_stopping_anything(fake_root, fake_release, run_activate):
    start = _deploy_first_release(fake_root, fake_release, run_activate)
    fake_release("b0a7024")
    r = run_activate("b0a7024", FAKE_LIVE_CHECK_RC="2")
    assert r.returncode != 0
    assert "live frame state check failed" in r.stderr
    assert os.readlink(fake_root.current_link) == "releases/b0a7001"
    assert _stop_lines(_calls(fake_root, start)) == []


def test_failing_live_move_smoke_blocks_swap(fake_root, fake_release, run_activate):
    fake_release("b0a7025")
    r = run_activate("b0a7025", FAKE_SMOKE_RC="1")
    assert r.returncode != 0
    assert "smoke check failed" in r.stderr


def test_same_sha_redeploy_repeats_backup_and_migration(fake_root, fake_release, run_activate):
    start = _deploy_first_release(fake_root, fake_release, run_activate)
    fake_release("b0a7001")
    r = run_activate("b0a7001")
    assert r.returncode == 0, r.stderr
    lines, migrations = _migration_lines(fake_root, start)
    assert len(migrations) == 2
    assert any("skypane_backup.py" in ln for ln in lines)


def test_failing_migrate_smoke_blocks_swap(fake_root, fake_release, run_activate):
    fake_release("b0a7010")
    r = run_activate("b0a7010", FAKE_SMOKE_RC="1")
    assert r.returncode != 0
    assert "smoke check failed" in r.stderr
    assert not fake_root.current_link.exists()


# ---- the fleet database migration runs after every step that can still abort


def _second_deploy_with_a_new_site_file(fake_root, fake_release, run_activate, **overrides):
    """A first deploy, then a second one whose rendered site file differs from
    the installed one (so Caddy validation really runs). Returns the call-log
    line count before the second run, the second run's own log lines (read
    after it), the archive listing before it, and its result."""
    _deploy_first_release(fake_root, fake_release, run_activate, sha="a11a001")
    fake_root.env_file.write_text(
        fake_root.env_file.read_text().replace("cfg.example.org", "cfg2.example.org")
    )
    fake_release("a11a002")
    start = len(fake_root.call_log.read_text().splitlines())
    archives = sorted(os.listdir(fake_root.backup_root / "archives"))
    result = run_activate("a11a002", **overrides)
    return start, archives, result


def _assert_aborted_before_fleet_db_was_touched(fake_root, start, archives, result):
    assert result.returncode != 0
    assert os.readlink(fake_root.current_link) == "releases/a11a001"
    lines, migrations = _migration_lines(fake_root, start)
    assert migrations == []
    assert not any(ln.startswith("runuser ") and "skypane_backup.py" in ln for ln in lines)
    assert sorted(os.listdir(fake_root.backup_root / "archives")) == archives
    assert not any(ln.startswith("systemctl daemon-reload") for ln in lines)


def test_caddy_validation_failure_leaves_fleet_db_unmigrated(fake_root, fake_release, run_activate):
    start, archives, result = _second_deploy_with_a_new_site_file(
        fake_root, fake_release, run_activate, FAKE_CADDY_RC="1")
    _assert_aborted_before_fleet_db_was_touched(fake_root, start, archives, result)
    assert "validation failed" in result.stderr
    assert fake_root.caddyfile.read_text() == fake_root.host_caddyfile_text
    assert "pub.example.org {" in fake_root.site_file.read_text()
    assert "cfg2.example.org" not in fake_root.site_file.read_text()


def test_unit_staging_failure_leaves_fleet_db_unmigrated(fake_root, fake_release, run_activate, tmp_path):
    not_a_directory = tmp_path / "units-are-a-file"
    not_a_directory.write_text("")
    start, archives, result = _second_deploy_with_a_new_site_file(
        fake_root, fake_release, run_activate, SYSTEMD_UNIT_DIR=not_a_directory)
    _assert_aborted_before_fleet_db_was_touched(fake_root, start, archives, result)
    assert fake_root.caddyfile.read_text() == fake_root.host_caddyfile_text
    assert "cfg2.example.org" not in fake_root.site_file.read_text()
    assert not (fake_root.sites_dir / ".skypane.caddy.new").exists()


def test_backup_gate_staging_failure_leaves_fleet_db_unmigrated(
        fake_root, fake_release, run_activate, tmp_path):
    not_a_directory = tmp_path / "gate-dir-is-a-file"
    not_a_directory.write_text("")
    start, archives, result = _second_deploy_with_a_new_site_file(
        fake_root, fake_release, run_activate, BACKUP_GATE_DIR=not_a_directory)
    _assert_aborted_before_fleet_db_was_touched(fake_root, start, archives, result)
    assert "cfg2.example.org" not in fake_root.site_file.read_text()


_STEP_MARKERS = {
    "validate": lambda ln: ln.startswith("caddy validate"),
    "backup": lambda ln: ln.startswith("runuser ") and "skypane_backup.py" in ln,
    "dry_run": lambda ln: ln.startswith("fleet_migrate ") and "--dry-run" in ln,
    "migrate": lambda ln: ln.startswith("fleet_migrate ") and "--dry-run" not in ln,
    "reload": lambda ln: ln.startswith("systemctl daemon-reload"),
    "enable": lambda ln: ln.startswith("systemctl enable"),
    "restart": lambda ln: ln.startswith("systemctl restart"),
}


def _step_positions(lines, *steps):
    """The index of the first call-log line of each named step, in the order
    the steps are named."""
    positions = []
    for step in steps:
        matches = [number for number, ln in enumerate(lines) if _STEP_MARKERS[step](ln)]
        assert matches, "no %s line in %r" % (step, lines)
        positions.append(matches[0])
    return positions


def test_fleet_migration_runs_after_validation_and_before_the_unit_install(
        fake_root, fake_release, run_activate):
    start, _, result = _second_deploy_with_a_new_site_file(fake_root, fake_release, run_activate)
    assert result.returncode == 0, result.stderr
    lines, migrations = _migration_lines(fake_root, start)
    steps = ("validate", "backup", "dry_run", "migrate", "reload", "enable", "restart")
    positions = _step_positions(lines, *steps)
    assert positions == sorted(positions) and len(set(positions)) == len(steps), dict(zip(steps, positions))
    assert len(migrations) == 2
    for line in migrations:
        assert "current=releases/a11a001" in line
    assert os.readlink(fake_root.current_link) == "releases/a11a002"


def test_a_redeploy_validates_caddy_before_the_backup_and_migration(
        fake_root, fake_release, run_activate):
    start = _deploy_first_release(fake_root, fake_release, run_activate, sha="a11a003")
    fake_root.env_file.write_text(
        fake_root.env_file.read_text().replace("cfg.example.org", "cfg3.example.org")
    )
    fake_release("a11a003")
    result = run_activate("a11a003")
    assert result.returncode == 0, result.stderr
    lines, _ = _migration_lines(fake_root, start)
    steps = ("validate", "backup", "dry_run", "migrate", "restart")
    positions = _step_positions(lines, *steps)
    assert positions == sorted(positions) and len(set(positions)) == len(steps), dict(zip(steps, positions))
    assert not any(_STEP_MARKERS["reload"](ln) for ln in lines)


def _hidden_entries(fake_root):
    return sorted(
        p.name for directory in (fake_root.unit_dir, fake_root.backup_gate_dir)
        for p in directory.iterdir() if p.name.startswith(".")
    )


def test_staging_directories_do_not_outlive_a_deploy_that_succeeds_or_aborts(
        fake_root, fake_release, run_activate):
    _deploy_first_release(fake_root, fake_release, run_activate, sha="a11a006")
    assert _hidden_entries(fake_root) == []
    assert (fake_root.unit_dir / "skypane-companion.service").is_file()
    assert (fake_root.backup_gate_dir / "backup_gate.py").is_file()

    fake_release("a11a007")
    result = run_activate("a11a007", FAKE_FLEET_MIGRATE_RC="1")
    assert result.returncode != 0
    assert "fleet migration failed" in result.stderr
    assert _hidden_entries(fake_root) == []
    assert os.readlink(fake_root.current_link) == "releases/a11a006"


def test_the_probe_checks_four_units_and_ignores_the_backup_timer(
        fake_root, fake_release, run_activate):
    fake_release("a11a008")
    result = run_activate("a11a008", FAKE_INACTIVE="skypane-backup.timer")
    assert result.returncode == 0, result.stderr
    asked = {
        ln.split()[-1] for ln in fake_root.call_log.read_text().splitlines()
        if ln.startswith("systemctl is-active")
    }
    assert asked == {
        "skypane-byos.service", "skypane-companion.service", "skypane-poll.timer", "caddy.service",
    }


def _replay_state(fake_root, tmp_path, label):
    """A fresh copy of the fake state directory for one replayed call."""
    state = tmp_path / ("replay-state-" + label)
    shutil.copytree(fake_root.state_dir, state)
    return state


def _replay_argv(call, fake_root, state, import_dir):
    mapped = []
    for arg in call["argv"]:
        if arg == str(fake_root.state_dir):
            arg = str(state)
        elif arg.startswith(str(fake_root.releases) + os.sep):
            arg = str(import_dir)
        mapped.append(arg)
    return [sys.executable, "-m", call["module"], *mapped]


def test_python_commands_run_with_their_real_argv(fake_root, fake_release, run_activate, tmp_path):
    _deploy_first_release(fake_root, fake_release, run_activate, sha="a11a004")
    fake_root.argv_log.write_text("")
    incoming = fake_release("a11a005")
    _add_firmware_releases(incoming, "fw-v1.0.0")
    result = run_activate("a11a005")
    assert result.returncode == 0, result.stderr

    calls = [json.loads(ln) for ln in fake_root.argv_log.read_text().splitlines()]
    modules = [call["module"] for call in calls]
    assert modules.count("server.firmware.cli") == 1
    assert modules.count("server.fleet_migrate") == 3  # smoke check, dry run, real run
    assert modules.count("server.live_frame_migrate") == 2  # smoke check, check
    import_dir = tmp_path / "empty-import-dir"
    import_dir.mkdir()
    for number, call in enumerate(calls):
        state = _replay_state(fake_root, tmp_path, str(number))
        argv = _replay_argv(call, fake_root, state, import_dir)
        done = subprocess.run(
            argv, cwd=_REPO_ROOT, env=child_env(), capture_output=True, text=True,
            timeout=120, check=False)
        assert done.returncode == 0, (argv, done.stdout, done.stderr)
        if call["module"] == "server.fleet_migrate" and "--help" not in call["argv"]:
            assert (state / "fleet.db").exists() == ("--dry-run" not in call["argv"]), argv


_ENV_RECORDING_CLI = (
    "#!/usr/bin/env python3\n"
    "import os, sys\n"
    "with open(os.environ['FAKE_IMPORT_ENV_LOG'], 'a') as f:\n"
    "    f.write(repr(os.environ.get('SKYPANE_ENABLE_SECOND_HARDWARE')) + chr(10))\n"
)


def _import_sees_switch(fake_root, fake_release, run_activate, monkeypatch, env_line):
    """Run activate.sh with `env_line` appended to skypane.env and return
    what the import step saw in SKYPANE_ENABLE_SECOND_HARDWARE (None when
    unset), or the sentinel "<no import>" when it did not run.
    """
    monkeypatch.delenv("SKYPANE_ENABLE_SECOND_HARDWARE", raising=False)
    if env_line is not None:
        with fake_root.env_file.open("a") as f:
            f.write(env_line + "\n")
    incoming = fake_release("e0e0001")
    _add_firmware_releases(incoming, "fw-v1.0.0")
    cli = incoming / "server" / "firmware" / "cli.py"
    cli.write_text(_ENV_RECORDING_CLI)
    env_log = fake_root.path / "import-env.log"
    result = run_activate("e0e0001", FAKE_IMPORT_ENV_LOG=env_log)
    assert result.returncode == 0, result.stderr
    if not env_log.exists():
        return "<no import>"
    seen = env_log.read_text().splitlines()
    assert len(seen) == 1
    return None if seen[0] == "None" else seen[0].strip("'")


def test_second_hardware_switch_is_forwarded_when_exactly_1(
    fake_root, fake_release, run_activate, monkeypatch
):
    seen = _import_sees_switch(
        fake_root, fake_release, run_activate, monkeypatch, "SKYPANE_ENABLE_SECOND_HARDWARE=1")
    assert seen == "1"
    assert not (fake_root.path / "pwned").exists()


@pytest.mark.parametrize(
    "env_line",
    [
        None,
        "SKYPANE_ENABLE_SECOND_HARDWARE=",
        "SKYPANE_ENABLE_SECOND_HARDWARE=0",
        "SKYPANE_ENABLE_SECOND_HARDWARE=true",
        "SKYPANE_ENABLE_SECOND_HARDWARE=11",
        "SKYPANE_ENABLE_SECOND_HARDWARE=\"1\"",
        "SKYPANE_ENABLE_SECOND_HARDWARE=1 ",
        "SKYPANE_ENABLE_SECOND_HARDWARE=$(touch /nonexistent-marker)",
        "#SKYPANE_ENABLE_SECOND_HARDWARE=1",
        " SKYPANE_ENABLE_SECOND_HARDWARE=1",
    ],
)
def test_second_hardware_switch_stays_unset_for_anything_but_1(
    fake_root, fake_release, run_activate, monkeypatch, env_line
):
    seen = _import_sees_switch(fake_root, fake_release, run_activate, monkeypatch, env_line)
    assert seen is None


def test_env_file_content_is_never_evaluated_by_the_switch_parser(
    fake_root, fake_release, run_activate, monkeypatch
):
    marker = fake_root.path / "switch-pwned"
    seen = _import_sees_switch(
        fake_root, fake_release, run_activate, monkeypatch,
        f"SKYPANE_ENABLE_SECOND_HARDWARE=$(touch {marker})")
    assert seen is None
    assert not marker.exists()


def _deploy_ok(fake_release, run_activate, sha):
    fake_release(sha)
    result = run_activate(sha)
    assert result.returncode == 0, result.stderr


def test_history_maintenance_smoke_failure_blocks_swap(fake_root, fake_release, run_activate):
    _deploy_ok(fake_release, run_activate, "aa00001")
    incoming = fake_release("aa00002")
    (incoming / "server" / "history_maintenance.py").write_text("import sys\nsys.exit(1)\n")

    result = run_activate("aa00002")

    assert result.returncode != 0
    assert "smoke check failed" in result.stderr
    assert os.readlink(fake_root.current_link) == "releases/aa00001"


def test_history_maintenance_units_are_installed(fake_root, fake_release, run_activate):
    _deploy_ok(fake_release, run_activate, "bb00001")

    for name in ("skypane-history-maintenance.service", "skypane-history-maintenance.timer"):
        assert (fake_root.unit_dir / name).is_file(), name


def test_history_maintenance_timer_is_never_enabled_or_started(
    fake_root, fake_release, run_activate
):
    _deploy_ok(fake_release, run_activate, "cc00001")
    _deploy_ok(fake_release, run_activate, "cc00002")
    _deploy_ok(fake_release, run_activate, "cc00002")

    log = fake_root.call_log.read_text().splitlines()
    for line in log:
        if line.startswith(("systemctl enable", "systemctl start", "systemctl restart")):
            assert "skypane-history-maintenance" not in line, line


def test_history_maintenance_timer_is_restarted_only_if_running_after_a_reload(
    fake_root, fake_release, run_activate
):
    _deploy_ok(fake_release, run_activate, "dd00001")

    log = fake_root.call_log.read_text()
    reload_idx = log.index("systemctl daemon-reload")
    try_idx = log.index("systemctl try-restart skypane-history-maintenance.timer")
    assert reload_idx < try_idx


def test_history_maintenance_journal_is_printed_on_a_failed_probe(
    fake_root, fake_release, run_activate
):
    _deploy_ok(fake_release, run_activate, "ee00001")
    fake_release("ee00002")

    result = run_activate(
        "ee00002", FAKE_INACTIVE="skypane-companion.service", PROBE_TIMEOUT_S="1"
    )

    assert result.returncode != 0
    assert any(
        line.startswith("journalctl") and "skypane-history-maintenance.service" in line
        for line in fake_root.call_log.read_text().splitlines()
    )


def test_ops_unit_is_installed_but_never_enabled_or_started(fake_root, fake_release, run_activate):
    _deploy_ok(fake_release, run_activate, "ff00001")
    _deploy_ok(fake_release, run_activate, "ff00002")

    assert (fake_root.unit_dir / "skypane-ops.service").is_file()
    for line in fake_root.call_log.read_text().splitlines():
        if line.startswith(("systemctl enable", "systemctl start", "systemctl restart")):
            assert "skypane-ops" not in line, line


def test_ops_unit_is_restarted_only_if_running_after_a_reload(fake_root, fake_release, run_activate):
    _deploy_ok(fake_release, run_activate, "ff00011")

    log = fake_root.call_log.read_text()
    assert log.index("systemctl daemon-reload") < log.index(
        "systemctl try-restart skypane-ops.service")


def test_ops_unit_follows_a_rollback(fake_root, fake_release, run_activate):
    _deploy_ok(fake_release, run_activate, "ff00021")
    fake_release("ff00022")

    result = run_activate("ff00022", FAKE_INACTIVE="skypane-companion.service", PROBE_TIMEOUT_S="1")

    assert result.returncode != 0
    # One try-restart per unit install (two deploys) and one on the rollback.
    assert fake_root.call_log.read_text().count("systemctl try-restart skypane-ops.service") == 3
