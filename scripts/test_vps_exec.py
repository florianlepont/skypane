# SPDX-License-Identifier: AGPL-3.0-only
"""scripts/test_vps_exec.py -- the owner command endpoint client, with the
HTTP calls replaced by fakes."""
import io
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import vps_exec  # noqa: E402


def test_runs_the_joined_command_and_returns_its_exit_code(capsys):
    calls = []

    def post(url, payload, timeout_s):
        calls.append((url, payload, timeout_s))
        return {"exit_code": 4, "stdout": "o\n", "stderr": "e\n", "timed_out": False}

    code = vps_exec.main(["--timeout", "10", "--", "systemctl", "status", "caddy"], post=post)
    assert code == 4
    assert calls == [("https://skypane.algernon.is/api/ops/exec",
                      {"command": "systemctl status caddy", "timeout_s": 10, "stdin": ""}, 40)]
    out = capsys.readouterr()
    assert (out.out, out.err) == ("o\n", "e\n")


def test_timeout_exits_124(capsys):
    result = {"exit_code": -9, "stdout": "", "stderr": "", "timed_out": True}
    assert vps_exec.main(["sleep", "9"], post=lambda *a: result) == 124
    assert "timed out" in capsys.readouterr().err


def test_truncation_is_reported(capsys):
    result = {"exit_code": 0, "stdout": "x", "stderr": "", "stdout_truncated": True}
    assert vps_exec.main(["cat", "big"], post=lambda *a: result) == 0
    assert "stdout truncated" in capsys.readouterr().err


def test_stdin_file_is_sent(tmp_path):
    source = tmp_path / "in.txt"
    source.write_text("payload")
    seen = {}

    def post(url, payload, timeout_s):
        seen.update(payload)
        return {"exit_code": 0}

    vps_exec.main(["--stdin-file", str(source), "cat"], post=post)
    assert seen["stdin"] == "payload"


def test_http_refusal_exits_2(capsys):
    def post(url, payload, timeout_s):
        raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, io.BytesIO(b'{"error": "unauthorized"}'))

    assert vps_exec.main(["true"], post=post) == 2
    assert "HTTP 401" in capsys.readouterr().err


def test_health_prints_the_answer(capsys):
    assert vps_exec.main(["--health"], get=lambda url, t: {"ok": True}) == 0
    assert capsys.readouterr().out.strip() == '{"ok": true}'
