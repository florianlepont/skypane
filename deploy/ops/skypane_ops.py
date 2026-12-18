#!/usr/bin/python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Owner command endpoint: runs one shell command per HTTPS request.

Lets an operator who cannot open an SSH connection (a cloud agent whose
only way out is an HTTPS proxy) run commands on the VPS. Caddy forwards
`/api/ops/*` on the companion hostname to this process on loopback.

Routes:
  GET  /api/ops/health  -> {"ok": true}, to check the token
  POST /api/ops/exec    -> runs {"command": str, "timeout_s": int,
                           "stdin": str} with `bash -c` and answers
                           {"exit_code", "stdout", "stderr", "timed_out",
                           "duration_s", "stdout_truncated",
                           "stderr_truncated"}

The command runs as the service user (`ubuntu`, the same account as an SSH
login, with the same passwordless sudo), so the token is as powerful as the
owner's SSH key.

Security invariants:
- Off unless the token file holds at least MIN_TOKEN_CHARS characters: the
  process exits at start-up, so Caddy answers 502 and nothing runs.
- Only the Authorization header authenticates. The token is compared as
  bytes with hmac.compare_digest and is never logged or echoed.
- Failed attempts are counted per client address (Caddy's X-Forwarded-For)
  and checked before the comparison, so a blocked client cannot test
  guesses.
- The child gets a fixed minimal environment, never this process's own,
  and runs in its own session so a timeout kills its whole process group.
- Each run is logged to the journal with its client, exit code, duration,
  the command's length and a short SHA-256 prefix of it (to match a run to
  the operator's own record); neither the command text nor its output is
  ever logged, so a value typed into a command never reaches the journal.
- Stdlib only and no import from the rest of the repository, so it keeps
  working when a release is broken.
"""
import argparse
import hashlib
import hmac
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, IO, List, Optional, Tuple

HEALTH_ROUTE = "/api/ops/health"
EXEC_ROUTE = "/api/ops/exec"
DEFAULT_PORT = 8644
MIN_TOKEN_CHARS = 32
TOKEN_CREDENTIAL = "ops-token"

MAX_BODY_BYTES = 1024 * 1024
MAX_OUTPUT_BYTES = 2 * 1024 * 1024
DEFAULT_TIMEOUT_S = 120
MAX_TIMEOUT_S = 900
MAX_CONCURRENT_RUNS = 4
# Hex characters of the command's SHA-256 written to the journal.
COMMAND_HASH_CHARS = 16

FAILURE_LIMIT = 10
FAILURE_WINDOW_S = 60.0

CHILD_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
_BEARER_PREFIX = "bearer "


class FailureThrottle:
    """At most FAILURE_LIMIT failed attempts per client in a sliding window."""

    def __init__(self, limit: int = FAILURE_LIMIT, window_s: float = FAILURE_WINDOW_S) -> None:
        self._limit = limit
        self._window_s = window_s
        self._failures: Dict[str, List[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, client: str, now: float) -> List[float]:
        recent = [t for t in self._failures.get(client, []) if now - t < self._window_s]
        if recent:
            self._failures[client] = recent
        else:
            self._failures.pop(client, None)
        return recent

    def blocked(self, client: str, now: float) -> bool:
        with self._lock:
            return len(self._recent(client, now)) >= self._limit

    def record_failure(self, client: str, now: float) -> None:
        with self._lock:
            self._failures[client] = self._recent(client, now) + [now]


def read_token(path: str) -> Optional[bytes]:
    """The token in `path` with surrounding whitespace removed, or None when
    the file is missing or the token is shorter than MIN_TOKEN_CHARS."""
    try:
        with open(path, "rb") as handle:
            value = handle.read().strip()
    except OSError:
        return None
    if len(value) < MIN_TOKEN_CHARS:
        return None
    return value


def default_token_path() -> str:
    """The systemd credential (LoadCredential=) when present."""
    directory = os.environ.get("CREDENTIALS_DIRECTORY", "")
    return os.path.join(directory, TOKEN_CREDENTIAL) if directory else ""


def presented_token(authorization: Optional[str]) -> Optional[bytes]:
    """The bytes after `Bearer `, or None for any other header shape."""
    if authorization is None or len(authorization) <= len(_BEARER_PREFIX):
        return None
    if authorization[:len(_BEARER_PREFIX)].lower() != _BEARER_PREFIX:
        return None
    # http.server decodes header bytes as latin-1, so this round-trips.
    return authorization[len(_BEARER_PREFIX):].encode("latin-1")


def parse_exec_request(body: bytes) -> Tuple[Optional[Dict[str, Any]], str]:
    """`(request, "")` for a valid exec body, else `(None, reason)`.

    The request has `command` (non-empty text), `timeout_s` (1 to
    MAX_TIMEOUT_S, default DEFAULT_TIMEOUT_S) and `stdin` (text, default
    empty). Unknown keys are refused so a typo is not silently ignored.
    """
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None, "body must be a JSON object"
    if not isinstance(data, dict):
        return None, "body must be a JSON object"
    unknown = set(data) - {"command", "timeout_s", "stdin"}
    if unknown:
        return None, "unknown keys: %s" % ", ".join(sorted(unknown))
    command = data.get("command")
    if not isinstance(command, str) or not command.strip():
        return None, "command must be a non-empty string"
    timeout_s = data.get("timeout_s", DEFAULT_TIMEOUT_S)
    if isinstance(timeout_s, bool) or not isinstance(timeout_s, int) \
            or not 1 <= timeout_s <= MAX_TIMEOUT_S:
        return None, "timeout_s must be an integer from 1 to %d" % MAX_TIMEOUT_S
    stdin = data.get("stdin", "")
    if not isinstance(stdin, str):
        return None, "stdin must be a string"
    return {"command": command, "timeout_s": timeout_s, "stdin": stdin}, ""


def command_digest(command: str) -> str:
    """The first COMMAND_HASH_CHARS hex characters of the command's SHA-256."""
    return hashlib.sha256(command.encode("utf-8")).hexdigest()[:COMMAND_HASH_CHARS]


def child_environment() -> Dict[str, str]:
    """A fixed environment for the command: never this process's own, which
    holds the credential directory path."""
    home = os.path.expanduser("~")
    user = os.environ.get("USER", "")
    env = {"PATH": CHILD_PATH, "HOME": home, "LANG": "C.UTF-8", "TERM": "dumb"}
    if user:
        env["USER"] = user
        env["LOGNAME"] = user
    return env


def _read_capped(handle: IO[bytes]) -> Tuple[str, bool]:
    handle.seek(0)
    data = handle.read(MAX_OUTPUT_BYTES + 1)
    truncated = len(data) > MAX_OUTPUT_BYTES
    return data[:MAX_OUTPUT_BYTES].decode("utf-8", errors="replace"), truncated


def _kill_group(process: "subprocess.Popen[bytes]") -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def run_command(command: str, timeout_s: int, stdin: str = "",
                cwd: Optional[str] = None) -> Dict[str, Any]:
    """Run `command` with `bash -c` and return the exec response.

    Output goes to temporary files, so a large output never sits in memory
    and only the first MAX_OUTPUT_BYTES of each stream are returned.
    """
    started = time.monotonic()
    timed_out = False
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        process = subprocess.Popen(
            ["/bin/bash", "-c", command], stdin=subprocess.PIPE, stdout=out, stderr=err,
            env=child_environment(), cwd=cwd or os.path.expanduser("~"),
            start_new_session=True)
        try:
            process.communicate(stdin.encode("utf-8"), timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_group(process)
        stdout, stdout_truncated = _read_capped(out)
        stderr, stderr_truncated = _read_capped(err)
    return {
        "exit_code": process.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "timed_out": timed_out,
        "duration_s": round(time.monotonic() - started, 3),
        "stdout_truncated": stdout_truncated,
        "stderr_truncated": stderr_truncated,
    }


class OpsServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: Tuple[str, int], token: bytes) -> None:
        super().__init__(address, OpsHandler)
        self.token = token
        self.throttle = FailureThrottle()
        self.runs = threading.BoundedSemaphore(MAX_CONCURRENT_RUNS)


class OpsHandler(BaseHTTPRequestHandler):
    server: OpsServer
    server_version = "skypane-ops"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # The default access line is replaced by the audit line in _exec.
        return

    def _client(self) -> str:
        forwarded = self.headers.get("X-Forwarded-For", "")
        # Caddy sets this header itself from the connecting address; the
        # last entry is the one it added.
        last = forwarded.split(",")[-1].strip()
        return last or self.client_address[0]

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8") + b"\n"
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        """Sends the refusal itself and returns False when not authorized."""
        client = self._client()
        now = time.monotonic()
        if self.server.throttle.blocked(client, now):
            self._send_json(429, {"error": "too many failed attempts"})
            return False
        token = presented_token(self.headers.get("Authorization"))
        if token is None or not hmac.compare_digest(token, self.server.token):
            self.server.throttle.record_failure(client, now)
            self._send_json(401, {"error": "unauthorized"})
            return False
        return True

    def do_GET(self) -> None:
        if self.path != HEALTH_ROUTE:
            self._send_json(404, {"error": "not found"})
            return
        if self._authorized():
            self._send_json(200, {"ok": True})

    def do_POST(self) -> None:
        if self.path != EXEC_ROUTE:
            self._send_json(404, {"error": "not found"})
            return
        if not self._authorized():
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(411, {"error": "Content-Length required"})
            return
        if not 0 < length <= MAX_BODY_BYTES:
            self._send_json(413, {"error": "body must be 1 byte to 1 MiB"})
            return
        request, reason = parse_exec_request(self.rfile.read(length))
        if request is None:
            self._send_json(400, {"error": reason})
            return
        self._exec(request)

    def _exec(self, request: Dict[str, Any]) -> None:
        if not self.server.runs.acquire(blocking=False):
            self._send_json(429, {"error": "too many commands running"})
            return
        try:
            result = run_command(request["command"], request["timeout_s"], request["stdin"])
        finally:
            self.server.runs.release()
        print(json.dumps({
            "event": "exec", "client": self._client(), "exit_code": result["exit_code"],
            "timed_out": result["timed_out"], "duration_s": result["duration_s"],
            "command_chars": len(request["command"]),
            "command_sha256": command_digest(request["command"]),
        }), flush=True)
        self._send_json(200, result)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SkyPane owner command endpoint")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--token-file", default=None,
                        help="defaults to the systemd credential %r" % TOKEN_CREDENTIAL)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    token = read_token(args.token_file or default_token_path())
    if token is None:
        print("skypane-ops: no token of at least %d characters; not starting" % MIN_TOKEN_CHARS,
              file=sys.stderr)
        return 1
    server = OpsServer((args.bind, args.port), token)
    print("skypane-ops: listening on %s:%d" % (args.bind, args.port), flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
