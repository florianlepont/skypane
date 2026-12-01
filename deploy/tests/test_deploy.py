# SPDX-License-Identifier: AGPL-3.0-only
"""deploy/tests/test_deploy.py -- deploy/deploy.sh. Runs the real
repository (git archive needs a real repo to work against -- this test
does not use the fake_root fixtures) with a fake `ssh` stub on PATH that
captures argv and, for the first call, the tar stream piped to its
stdin -- so this test exercises deploy.sh's actual git archive/ssh
transport, not a mock of it.
"""
import os
import signal
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from companion_app_server import default_auth0_env, pick_free_port
from skypane_test_support import child_env

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_DEPLOY_SH = _REPO_ROOT / "deploy" / "deploy.sh"


def _write_ssh_stub(bindir, log_path):
    """A fake ssh: logs its own argv, and for the tar-extraction call
    (identified by its remote command containing "tar -x") captures
    whatever was piped to its stdin so the test can inspect the tar
    listing. For the activate.sh call, its exit status is controlled by
    FAKE_SSH_ACTIVATE_RC (default 0) so deploy.sh's own exit-status
    propagation can be exercised both ways.
    """
    script = bindir / "ssh"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import sys\n"
        f"_LOG = {str(log_path)!r}\n"
        "_args = sys.argv[1:]\n"
        "with open(_LOG, 'a') as f:\n"
        "    f.write('ssh ' + ' '.join(_args) + chr(10))\n"
        "_remote = _args[-1] if _args else ''\n"
        "if 'tar -x' in _remote:\n"
        "    data = sys.stdin.buffer.read()\n"
        "    _cap = os.environ.get('STUB_SSH_TAR_CAPTURE')\n"
        "    if _cap:\n"
        "        with open(_cap, 'wb') as tf:\n"
        "            tf.write(data)\n"
        "    sys.exit(0)\n"
        "if 'activate.sh' in _remote:\n"
        "    sys.exit(int(os.environ.get('FAKE_SSH_ACTIVATE_RC', '0')))\n"
        "sys.exit(0)\n"
    )
    script.chmod(0o755)


def _write_ssh_stub_capturing_firmware(bindir, log_path, code_capture, firmware_capture):
    """Like _write_ssh_stub, but for a run where deploy.sh streams two
    tar archives over ssh (the code tree, then firmware releases): the
    firmware-releases install/tar call is told apart from the code one
    by its remote command containing "firmware-releases", so each
    stream's stdin is captured into its own file.
    """
    script = bindir / "ssh"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import sys\n"
        f"_LOG = {str(log_path)!r}\n"
        "_args = sys.argv[1:]\n"
        "with open(_LOG, 'a') as f:\n"
        "    f.write('ssh ' + ' '.join(_args) + chr(10))\n"
        "_remote = _args[-1] if _args else ''\n"
        "if 'tar -x' in _remote and 'firmware-releases' in _remote:\n"
        "    data = sys.stdin.buffer.read()\n"
        f"    with open({str(firmware_capture)!r}, 'wb') as tf:\n"
        "        tf.write(data)\n"
        "    sys.exit(0)\n"
        "if 'tar -x' in _remote:\n"
        "    data = sys.stdin.buffer.read()\n"
        f"    with open({str(code_capture)!r}, 'wb') as tf:\n"
        "        tf.write(data)\n"
        "    sys.exit(0)\n"
        "if 'activate.sh' in _remote:\n"
        "    sys.exit(int(os.environ.get('FAKE_SSH_ACTIVATE_RC', '0')))\n"
        "sys.exit(0)\n"
    )
    script.chmod(0o755)


def _run_deploy_with_firmware(tmp_path, firmware_dir):
    bindir = tmp_path / "sshbin"
    bindir.mkdir()
    log_path = tmp_path / "ssh-calls.log"
    log_path.write_text("")
    code_capture = tmp_path / "captured-code.tar"
    firmware_capture = tmp_path / "captured-firmware.tar"
    _write_ssh_stub_capturing_firmware(bindir, log_path, code_capture, firmware_capture)

    env = dict(os.environ)
    env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
    env["SKYPANE_FIRMWARE_DIR"] = str(firmware_dir)

    result = subprocess.run(
        ["bash", str(_DEPLOY_SH), "ubuntu@203.0.113.10"],
        cwd=str(_REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return result, log_path, code_capture, firmware_capture


def _run_deploy(tmp_path, args=("ubuntu@203.0.113.10",), extra_env=None):
    bindir = tmp_path / "sshbin"
    bindir.mkdir()
    log_path = tmp_path / "ssh-calls.log"
    log_path.write_text("")
    tar_capture = tmp_path / "captured.tar"
    _write_ssh_stub(bindir, log_path)

    env = dict(os.environ)
    env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
    env["STUB_SSH_TAR_CAPTURE"] = str(tar_capture)
    if extra_env:
        env.update(extra_env)

    result = subprocess.run(
        ["bash", str(_DEPLOY_SH), *args],
        cwd=str(_REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return result, log_path, tar_capture


def _head_sha():
    return subprocess.run(
        ["git", "-C", str(_REPO_ROOT), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def test_deploy_streams_committed_tree_then_runs_activate(tmp_path):
    result, log_path, tar_capture = _run_deploy(tmp_path)
    assert result.returncode == 0, result.stderr

    calls = [line for line in log_path.read_text().splitlines() if line.strip()]
    assert len(calls) == 2, calls

    sha = _head_sha()
    incoming = f"/opt/skypane/releases/.incoming-{sha}"

    assert "tar -x" in calls[0]
    assert "activate.sh" in calls[1]
    assert f"sudo bash '{incoming}/deploy/activate.sh' '{sha}' '{incoming}'" in calls[1]

    with tarfile.open(str(tar_capture), "r:") as tar:
        names = tar.getnames()

    for expected in (
        "deploy/activate.sh",
        "deploy/render_caddyfile.sh",
        "deploy/backup/backup_gate.py",
        "companion/app.py",
        "server/poll_loop.py",
        "stub-server/byos_server.py",
        "server/data/runway3.json",
        "firmware/signing/skypane-signing-pubkey.pem",
    ):
        assert expected in names, expected

    assert not any(n.startswith("server/state/") for n in names)
    assert not any(".venv/" in n for n in names)
    assert "deploy/skypane.env" not in names


def test_activate_failure_propagates_nonzero_exit(tmp_path):
    result, _, _ = _run_deploy(tmp_path, extra_env={"FAKE_SSH_ACTIVATE_RC": "1"})
    assert result.returncode != 0


def test_activate_success_propagates_zero_exit(tmp_path):
    result, _, _ = _run_deploy(tmp_path, extra_env={"FAKE_SSH_ACTIVATE_RC": "0"})
    assert result.returncode == 0


def test_no_argument_prints_usage_and_fails(tmp_path):
    result, _, _ = _run_deploy(tmp_path, args=())
    assert result.returncode != 0
    assert "ubuntu@" in result.stderr


def test_no_rsync_or_sha256sum_in_deploy_sh():
    text = _DEPLOY_SH.read_text()
    assert "rsync" not in text
    assert "sha256sum" not in text


# --- SKYPANE_FIRMWARE_DIR: second tar stream for published releases --------


def test_firmware_dir_set_streams_second_tar_and_leaves_code_stream_unchanged(tmp_path):
    firmware_dir = tmp_path / "firmware-out"
    (firmware_dir / "fw-v1.0.0").mkdir(parents=True)
    (firmware_dir / "fw-v1.0.0" / "skypane-fw-v1.0.0.bin").write_bytes(b"image")
    (firmware_dir / "fw-v1.0.0" / "release.json").write_text("{}")

    result, log_path, code_capture, firmware_capture = _run_deploy_with_firmware(tmp_path, firmware_dir)
    assert result.returncode == 0, result.stderr

    calls = [line for line in log_path.read_text().splitlines() if line.strip()]
    assert len(calls) == 3, calls
    assert "firmware-releases" not in calls[0]
    assert "tar -x" in calls[0]
    assert "firmware-releases" in calls[1]
    assert "tar -x" in calls[1]
    assert "activate.sh" in calls[2]

    with tarfile.open(str(firmware_capture), "r:") as tar:
        firmware_names = tar.getnames()
    assert "./fw-v1.0.0/skypane-fw-v1.0.0.bin" in firmware_names
    assert "./fw-v1.0.0/release.json" in firmware_names

    with tarfile.open(str(code_capture), "r:") as tar:
        code_names = tar.getnames()
    assert "deploy/activate.sh" in code_names
    assert not any(n.startswith("fw-v1.0.0") for n in code_names)


def test_firmware_dir_unset_streams_only_the_code_archive(tmp_path):
    result, log_path, tar_capture = _run_deploy(tmp_path)
    assert result.returncode == 0, result.stderr
    calls = [line for line in log_path.read_text().splitlines() if line.strip()]
    assert len(calls) == 2, calls
    assert not any("firmware-releases" in call for call in calls)


def test_firmware_dir_set_but_not_a_directory_exits_1_before_any_ssh_call(tmp_path):
    missing = tmp_path / "does-not-exist"
    result, log_path, _ = _run_deploy(tmp_path, extra_env={"SKYPANE_FIRMWARE_DIR": str(missing)})
    assert result.returncode != 0
    assert "SKYPANE_FIRMWARE_DIR" in result.stderr
    calls = [line for line in log_path.read_text().splitlines() if line.strip()]
    assert calls == []


# --- the release archive carries no test suite --------------------------------

# The trees deploy.sh archives, as the pathspec names them.
_SHIPPED_ROOTS = ("server", "stub-server", "companion", "deploy")
# Data directories only the tests read; nothing in production opens them.
_TEST_ONLY_DATA_DIRS = ("server/fixtures/", "companion/testdata/")


def _is_test_only(name):
    """Whether a path is part of the test suite or its test-only data."""
    parts = name.split("/")
    base = parts[-1]
    return (
        (base.startswith("test_") and base.endswith(".py"))
        or base == "conftest.py"
        or "tests" in parts[:-1]
        or name.startswith(_TEST_ONLY_DATA_DIRS)
    )


def _archive_files(tmp_path):
    """The regular files of the code archive the real deploy.sh streams."""
    result, _, tar_capture = _run_deploy(tmp_path)
    assert result.returncode == 0, result.stderr
    with tarfile.open(str(tar_capture), "r:") as tar:
        return {m.name for m in tar.getmembers() if m.isfile()}


def _tracked_production_files():
    """Every tracked file under the shipped trees at HEAD that is not part of
    the test suite and not under server/state/."""
    listing = subprocess.run(
        ["git", "-C", str(_REPO_ROOT), "ls-tree", "-r", "--name-only", "-z", "HEAD", "--", *_SHIPPED_ROOTS],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return {
        n for n in listing.split("\0")
        if n and not n.startswith("server/state/") and not _is_test_only(n)
    }


def test_archive_ships_no_test_module_conftest_or_test_data(tmp_path):
    shipped = _archive_files(tmp_path)

    leaked = sorted(n for n in shipped if _is_test_only(n))
    assert leaked == [], "%d test-suite files in the release, first: %s" % (len(leaked), leaked[:5])

    production = _tracked_production_files()
    assert production, "no production file found at HEAD"
    missing = sorted(production - shipped)
    assert missing == [], "production files missing from the release: %s" % missing[:5]
    assert "server/data/runway3.json" in shipped
    assert "firmware/signing/skypane-signing-pubkey.pem" in shipped


# --- the stripped release still passes what activate.sh runs on it --------------

_SERVER_START_DEADLINE_S = 30.0
_FIRST_MIGRATION_OWNER = "owner@example.test"


def _extract_release(tmp_path):
    """Extract the code archive the real deploy.sh streams into its own tree."""
    _archive_files(tmp_path)
    release = tmp_path / "release"
    release.mkdir()
    with tarfile.open(str(tmp_path / "captured.tar"), "r:") as tar:
        tar.extractall(release, filter="data")
    return release


def _run_in_release(release, argv):
    """Run argv from the release root like activate.sh does, and return the
    finished process."""
    return subprocess.run(
        argv, cwd=str(release), env=child_env(), capture_output=True, text=True,
        timeout=120, check=False,
    )


def _assert_pre_swap_steps_pass(release, state_dir):
    """The byte-compile, the six smoke commands and the fleet.db steps of
    activate.sh, with its argv, on the extracted release."""
    py = sys.executable
    steps = [
        [py, "-m", "compileall", "-q", str(release)],
        [py, str(release / "companion" / "app.py"), "--help"],
        [py, str(release / "server" / "poll_loop.py"), "--help"],
        [py, str(release / "stub-server" / "byos_server.py"), "--help"],
        [py, str(release / "deploy" / "backup" / "skypane_backup.py"), "--help"],
        [py, str(release / "server" / "history_maintenance.py"), "--help"],
        [py, "-m", "server.fleet_migrate", "--help"],
        [py, "-m", "server.fleet_migrate", "--state-dir", str(state_dir),
         "--owner-email", _FIRST_MIGRATION_OWNER, "--dry-run"],
        [py, "-m", "server.fleet_migrate", "--state-dir", str(state_dir),
         "--owner-email", _FIRST_MIGRATION_OWNER],
        [py, str(release / "stub-server" / "byos_server.py"), "--check-fleet",
         "--state-dir", str(state_dir)],
    ]
    for argv in steps:
        done = _run_in_release(release, argv)
        assert done.returncode == 0, (argv, done.stdout, done.stderr)


def _start_release_servers(release, state_dir, ports, logs):
    """The device server and the companion, started from the release tree with
    the argv of their unit files, on loopback ports; returns the two processes."""
    py = sys.executable
    panel = state_dir / "panel.bin"
    panel.write_bytes(bytes(960000))
    byos = [py, str(release / "stub-server" / "byos_server.py"), "--image", str(panel),
            "--bind", "127.0.0.1", "--port", str(ports[0]), "--sleep", "3600",
            "--state-dir", str(state_dir), "--image-url-scheme", "https"]
    companion = [py, str(release / "companion" / "app.py"), "--port", str(ports[1]),
                 "--state-dir", str(state_dir),
                 "--geofence", str(release / "server" / "data" / "runway3.json"),
                 "--bind", "127.0.0.1"]
    env = child_env(os.environ)
    env.update(default_auth0_env())
    procs = []
    for argv, log in zip((byos, companion), logs):
        with open(log, "w") as out:
            procs.append(subprocess.Popen(
                argv, cwd=str(release), env=env, stdout=out,
                stderr=subprocess.STDOUT, start_new_session=True))
    return procs


def _status_of(url):
    """The HTTP status of a GET, or None while nothing answers yet."""
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except OSError:
        return None


def _wait_for_status(url, procs, logs):
    """Poll url until it answers, failing fast when a server process died."""
    deadline = time.monotonic() + _SERVER_START_DEADLINE_S
    while time.monotonic() < deadline:
        status = _status_of(url)
        if status is not None:
            return status
        for proc, log in zip(procs, logs):
            assert proc.poll() is None, "server exited early: %s" % Path(log).read_text()
        time.sleep(0.1)
    raise AssertionError("no answer from %s" % url)


def _stop(procs):
    for proc in procs:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
    for proc in procs:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=10)


def test_archive_without_tests_passes_the_activate_smoke_and_loopback_probes(tmp_path):
    release = _extract_release(tmp_path)
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    _assert_pre_swap_steps_pass(release, state_dir)

    ports = (pick_free_port(), pick_free_port())
    logs = (tmp_path / "byos.log", tmp_path / "companion.log")
    procs = _start_release_servers(release, state_dir, ports, logs)
    try:
        device = _wait_for_status("http://127.0.0.1:%d/device/v1/display" % ports[0], procs, logs)
        sign_in = _wait_for_status("http://127.0.0.1:%d/login" % ports[1], procs, logs)
    finally:
        _stop(procs)
    assert device == 401
    assert sign_in == 200
