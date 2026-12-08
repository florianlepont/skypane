# SPDX-License-Identifier: AGPL-3.0-only
"""The real esptool-js library, served by the companion, driven in a real
Chromium against a simulated ESP32-S3 injected as `navigator.serial`.

What is proven here is the seam every flashing test builds on: the unmodified
bundle detects the chip, reads its MAC, uploads the flasher stub, writes
compressed regions and checks each with the chip's MD5, under the companion's unchanged
Content-Security-Policy, with failures that can be injected on command. What
stays unproven without hardware is Chrome's own Web Serial reset handling.
"""
import base64
import collections

import pytest

import frame_prep_browser_support as fp
from companion import page_policy
from companion_app_server import http_request

Seam = collections.namedtuple("Seam", "page watch response")

_TRACING_ON_JS = """async ([bundlePath, regions]) => {
  const { ESPLoader, Transport } = await import(bundlePath);
  const port = await navigator.serial.requestPort();
  const transport = new Transport(port, true);
  const loader = new ESPLoader({
    transport, baudrate: 115200, romBaudrate: 115200,
    terminal: { clean() {}, write() {}, writeLine() {} }, debugLogging: false });
  await loader.main();
  const secret = regions.find((region) => region.name === "secret");
  const data = Uint8Array.from(atob(secret.data), (c) => c.charCodeAt(0));
  await loader.writeFlash({
    fileArray: [{ address: secret.address, data }],
    flashSize: "keep", flashMode: "keep", flashFreq: "keep",
    eraseAll: false, compress: false });
  return true;
}"""


@pytest.fixture
def seam(new_context, app_server_in_process):
    context = new_context()
    fp.install(context)
    page = context.new_page()
    watch = fp.PageWatch(page)
    response = fp.open_login_page(page, app_server_in_process)
    yield Seam(page, watch, response)
    context.close()


def _connected(seam):
    info = fp.connect(seam.page)
    regions = fp.sample_regions()
    fp.load_regions(seam.page, regions)
    return info, regions


def test_seam_round_trip(seam):
    info, regions = _connected(seam)
    assert info["chip"].startswith("ESP32-S3")
    assert info["mac"] == "02:00:00:00:00:01"

    written = fp.write_regions(seam.page)
    assert written == {"value": True, "elapsedMs": written["elapsedMs"]}
    snapshot = fp.chip_snapshot(seam.page)
    assert snapshot["stub"] is True
    assert snapshot["writes"] == [[r["address"], len(r["data"])] for r in regions]
    for region in regions:
        stored = fp.read_flash(seam.page, region["address"], len(region["data"]))
        assert fp.sha256_hex(stored) == fp.sha256_hex(region["data"]), region["name"]

    verdicts = fp.verify_regions(seam.page)["value"]
    assert [v["name"] for v in verdicts] == [r["name"] for r in regions]
    assert all(v["match"] for v in verdicts)
    assert [v["expected"] for v in verdicts] == [fp.md5_hex(r["data"]) for r in regions]
    assert [v["actual"] for v in verdicts] == [fp.md5_hex(r["data"]) for r in regions]
    snapshot = fp.chip_snapshot(seam.page)
    assert snapshot["md5Commands"] == len(regions)
    assert snapshot["readCommands"] == 0, "the verification reads no flash back over the link"
    assert fp.finish(seam.page)["value"] is True
    assert fp.finish(seam.page)["value"] is True, "finishing twice is safe"


def test_seam_selects_the_usb_jtag_reset_sequence(seam):
    _connected(seam)
    snapshot = fp.chip_snapshot(seam.page)
    port_ids = seam.page.evaluate(
        "async () => { const p = await navigator.serial.requestPort(); return p.getInfo(); }")
    assert (port_ids["usbVendorId"], port_ids["usbProductId"]) == (0x303A, 0x1001)
    # The sequence that enters the ROM loader over USB serial/JTAG toggles
    # DTR and RTS and ends by releasing the chip into download mode.
    assert len(snapshot["signals"]) >= 8
    assert any(reset["kind"] == "download" for reset in snapshot["resets"])
    before = len(snapshot["signals"])
    assert fp.finish(seam.page)["value"] is True
    after = fp.chip_snapshot(seam.page)["signals"]
    assert len(after) > before, "finish asks the chip to restart"
    assert after[before] == {"requestToSend": False}


def test_seam_link_drop(seam):
    _connected(seam)
    fp.drop_link_after(seam.page, 20000)
    result = fp.write_regions(seam.page)
    assert "error" in result, result
    assert result["elapsedMs"] < 15000
    snapshot = fp.chip_snapshot(seam.page)
    assert [e["type"] for e in snapshot["events"]] == ["link-dropped"]
    assert [0x20000, 40000] not in snapshot["writes"]
    released = fp.finish(seam.page)
    assert released["value"] is True
    assert released["elapsedMs"] < 10000


def test_seam_flip_detected(seam):
    _, regions = _connected(seam)
    assert fp.write_regions(seam.page)["value"] is True
    flipped = next(r for r in regions if r["name"] == "secret")
    fp.flip_digest(seam.page, flipped["address"])
    verdicts = {v["name"]: v for v in fp.verify_regions(seam.page)["value"]}
    assert not verdicts["secret"]["match"]
    assert verdicts["secret"]["actual"] != fp.md5_hex(flipped["data"])
    for name, verdict in verdicts.items():
        if name != "secret":
            assert verdict["match"], name
    # The flash itself holds the written bytes; only the chip's digest differed.
    stored = fp.read_flash(seam.page, flipped["address"], len(flipped["data"]))
    assert stored == flipped["data"]


def test_seam_no_trace_leak(seam):
    _, regions = _connected(seam)
    assert fp.write_regions(seam.page)["value"] is True
    assert all(v["match"] for v in fp.verify_regions(seam.page)["value"])
    fp.finish(seam.page)
    canary = fp.CANARY.decode("ascii")
    hex_canary = fp.CANARY.hex()
    assert canary not in seam.watch.console_text()
    assert hex_canary not in seam.watch.console_text().replace(" ", "")
    lines = "\n".join(fp.terminal_lines(seam.page))
    assert canary not in lines
    assert hex_canary not in lines.replace(" ", "")
    assert "Write " not in seam.watch.console_text(), "no per-packet trace line at all"
    assert lines, "the terminal sink did receive progress lines"
    assert not [t for t in fp.terminal_lines(seam.page) if t.startswith("Debug: ")]


def test_seam_trace_detector_sees_the_canary_when_tracing_is_on(seam):
    # The control for the test above: the library's own tracing, switched on
    # in a page that bypasses the wrapper, does put the written bytes in the
    # console, so an absent canary above means something.
    regions = fp.sample_regions()
    payload = [{"name": r["name"], "address": r["address"],
                "data": base64.b64encode(r["data"]).decode("ascii")}
               for r in regions]
    seam.page.evaluate(_TRACING_ON_JS, [fp.ESPTOOL_MODULE, payload])
    text = seam.watch.console_text()
    assert "Write " in text
    assert fp.CANARY.decode("ascii") in text


def test_seam_origin_and_policy(seam, blocked_requests):
    headers = {k.lower(): v for k, v in seam.response.all_headers().items()}
    assert headers["content-security-policy"] == page_policy.CONTENT_SECURITY_POLICY
    assert headers["permissions-policy"] == page_policy.PERMISSIONS_POLICY
    _, regions = _connected(seam)
    assert fp.write_regions(seam.page)["value"] is True
    assert all(v["match"] for v in fp.verify_regions(seam.page)["value"])
    fp.finish(seam.page)
    assert blocked_requests == []
    assert seam.watch.violations() == []
    assert seam.watch.csp_console_errors() == []
    assert seam.watch.page_errors == []
    assert len(regions) == 5


def test_fake_is_never_served(app_server_in_process):
    for route in ("/static/fake_esp32s3.js", "/static/frame-prep/fake_esp32s3.js",
                  "/static/vendor/esptool-js/fake_esp32s3.js", "/test-support/fake_esp32s3.js",
                  "/fake_esp32s3.js"):
        status, _headers, body = http_request(app_server_in_process.url(route))
        assert status in (301, 302, 303, 307, 308, 401, 403, 404), route
        assert b"requestPort" not in body, route


def test_seam_assets_are_served_verbatim(app_server_in_process):
    status, headers, body = http_request(
        app_server_in_process.url("/static/frame-prep/flasher.js"))
    assert status == 200
    assert headers["Content-Type"].split(";")[0] == "text/javascript"
    assert b"writeRegions" in body and b"verifyRegions" in body
