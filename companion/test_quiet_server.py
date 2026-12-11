# SPDX-License-Identifier: AGPL-3.0-only
"""The companion's server stays quiet when a browser aborts a response and
still reports every other exception."""
from http.server import BaseHTTPRequestHandler

import pytest

from companion import quiet_server


@pytest.fixture
def server():
    httpd = quiet_server.QuietHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    yield httpd
    httpd.server_close()


def _report(httpd, error):
    try:
        raise error
    except Exception:
        httpd.handle_error(None, ("127.0.0.1", 1))


@pytest.mark.parametrize("error", (
    BrokenPipeError(32, "Broken pipe"), ConnectionResetError(104, "reset"),
    ConnectionAbortedError(103, "aborted")))
def test_a_client_abort_leaves_no_traceback(server, capsys, error):
    _report(server, error)
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


def test_any_other_exception_is_still_reported(server, capsys):
    _report(server, ValueError("a real bug"))
    err = capsys.readouterr().err
    assert "Traceback" in err and "a real bug" in err


def test_a_burst_of_simultaneous_connections_is_all_served():
    """sixty browsers' worth of connections arriving at once queue up and are answered; none
    is reset"""
    import http.client
    import threading
    import time

    class Slow(BaseHTTPRequestHandler):
        def do_GET(self):
            time.sleep(0.05)
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args):
            pass

    httpd = quiet_server.QuietHTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    statuses = []

    def fetch():
        conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=20)
        try:
            conn.request("GET", "/")
            statuses.append(conn.getresponse().status)
        except OSError as error:
            statuses.append(repr(error))
        finally:
            conn.close()

    barrier = threading.Barrier(60)

    def start():
        barrier.wait()
        fetch()

    threads = [threading.Thread(target=start) for _ in range(60)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    httpd.shutdown()
    httpd.server_close()
    assert statuses == [200] * 60
