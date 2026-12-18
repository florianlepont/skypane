# SPDX-License-Identifier: AGPL-3.0-only
"""deploy/tests/test_ops.py -- the owner command endpoint, exercised over a
real loopback HTTP server running real commands as the test user."""

import hashlib
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_REPO_ROOT / "deploy" / "ops"))

import skypane_ops  # noqa: E402

TOKEN = "t" * 40


@pytest.fixture
def ops_url():
    server = skypane_ops.OpsServer(("127.0.0.1", 0), TOKEN.encode())
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:%d" % server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def _call(url, path, body=None, token=TOKEN, headers=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    request = urllib.request.Request(url + path, data=data, method="GET" if body is None else "POST")
    if token is not None:
        request.add_header("Authorization", "Bearer " + token)
    for name, value in (headers or {}).items():
        request.add_header(name, value)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_health_answers_with_the_token(ops_url):
    assert _call(ops_url, "/api/ops/health") == (200, {"ok": True})


def test_exec_returns_output_and_exit_code(ops_url):
    status, result = _call(ops_url, "/api/ops/exec",
                           {"command": "echo out; echo err >&2; exit 3"})
    assert status == 200
    assert result["stdout"] == "out\n"
    assert result["stderr"] == "err\n"
    assert result["exit_code"] == 3
    assert result["timed_out"] is False


def test_exec_passes_stdin(ops_url):
    _, result = _call(ops_url, "/api/ops/exec", {"command": "tr a-z A-Z", "stdin": "abc"})
    assert result["stdout"] == "ABC"


def test_exec_child_does_not_inherit_the_server_environment(ops_url, monkeypatch):
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", "/run/credentials/skypane-ops.service")
    _, result = _call(ops_url, "/api/ops/exec", {"command": "env"})
    assert "CREDENTIALS_DIRECTORY" not in result["stdout"]
    assert "PATH=" + skypane_ops.CHILD_PATH in result["stdout"].splitlines()


def test_exec_timeout_kills_the_whole_process_group(ops_url, tmp_path):
    marker = tmp_path / "late"
    started = time.monotonic()
    _, result = _call(ops_url, "/api/ops/exec", {
        "command": "(sleep 3; touch %s) & sleep 30" % marker, "timeout_s": 1})
    assert result["timed_out"] is True
    assert time.monotonic() - started < 10
    time.sleep(3.5)
    assert not marker.exists()


def test_exec_output_is_capped(ops_url, monkeypatch):
    monkeypatch.setattr(skypane_ops, "MAX_OUTPUT_BYTES", 1000)
    _, result = _call(ops_url, "/api/ops/exec", {"command": "head -c 5000 /dev/zero | tr '\\0' x"})
    assert len(result["stdout"]) == 1000
    assert result["stdout_truncated"] is True
    assert result["stderr_truncated"] is False


@pytest.mark.parametrize("token", [None, "wrong" * 10, ""])
def test_wrong_or_missing_token_is_refused_and_runs_nothing(ops_url, tmp_path, token):
    marker = tmp_path / "ran"
    status, body = _call(ops_url, "/api/ops/exec", {"command": "touch %s" % marker}, token=token)
    assert status == 401
    assert body == {"error": "unauthorized"}
    assert not marker.exists()


def test_failures_are_throttled_per_client_before_the_comparison(ops_url):
    client = {"X-Forwarded-For": "198.51.100.7"}
    for _ in range(skypane_ops.FAILURE_LIMIT):
        assert _call(ops_url, "/api/ops/health", token="x" * 40, headers=client)[0] == 401
    assert _call(ops_url, "/api/ops/health", headers=client)[0] == 429
    assert _call(ops_url, "/api/ops/health", headers={"X-Forwarded-For": "198.51.100.8"})[0] == 200


@pytest.mark.parametrize("body,reason", [
    (b"not json", "body must be a JSON object"),
    ([], "body must be a JSON object"),
    ({"command": ""}, "command must be a non-empty string"),
    ({"command": "true", "timeout_s": 0}, "timeout_s must be an integer from 1 to 900"),
    ({"command": "true", "timeout_s": True}, "timeout_s must be an integer from 1 to 900"),
    ({"command": "true", "stdin": 3}, "stdin must be a string"),
    ({"command": "true", "cwd": "/"}, "unknown keys: cwd"),
])
def test_invalid_bodies_are_refused(ops_url, body, reason):
    assert _call(ops_url, "/api/ops/exec", body) == (400, {"error": reason})


def test_unknown_paths_answer_404(ops_url):
    assert _call(ops_url, "/api/ops/other")[0] == 404
    assert _call(ops_url, "/api/ops/other", {"command": "true"})[0] == 404


def test_read_token_requires_the_minimum_length(tmp_path):
    path = tmp_path / "token"
    path.write_text("short\n")
    assert skypane_ops.read_token(str(path)) is None
    path.write_text(TOKEN + "\n")
    assert skypane_ops.read_token(str(path)) == TOKEN.encode()
    assert skypane_ops.read_token(str(tmp_path / "missing")) is None


def test_main_refuses_to_start_without_a_token(tmp_path, capsys):
    assert skypane_ops.main(["--token-file", str(tmp_path / "missing")]) == 1
    assert "not starting" in capsys.readouterr().err


def test_the_journal_line_names_the_run_without_the_command_text(ops_url, capsys):
    command = "echo journal-marker-7f3a; exit 2"
    status, result = _call(ops_url, "/api/ops/exec", {"command": command})
    assert status == 200 and result["exit_code"] == 2
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()
             if line.startswith("{")]
    assert len(lines) == 1
    entry = lines[0]
    assert "journal-marker-7f3a" not in json.dumps(entry)
    assert "command" not in entry
    assert entry["event"] == "exec" and entry["exit_code"] == 2
    assert entry["command_chars"] == len(command)
    assert entry["command_sha256"] == hashlib.sha256(command.encode()).hexdigest()[:16]
    assert isinstance(entry["duration_s"], float) and entry["timed_out"] is False
