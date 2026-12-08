# SPDX-License-Identifier: AGPL-3.0-only
"""What the Prepare page checks before it writes anything, in a real Chromium.

Three claims, each proven against the real vendored esptool-js and the
simulated ESP32-S3 where the flow is involved:

- a downloaded file that differs from the manifest, or an app image that
  carries another signing key's modulus, stops the flow before the serial
  port is requested;
- a chip of another family or a smaller flash is refused after the chip is
  read and before the server is asked or a byte is written, and the chip is
  restarted and the port closed;
- the write plan is built from the manifest alone, in a fixed order, and a
  layout that overlaps or leaves the flash is refused.

The pure checks are exercised on the served modules with `page.evaluate`; the
flow tests drive the page. What these checks defend against is registry
content that differs from what was published and a board that is not the
chosen type. They do not defend against a compromised companion, which could
serve altered page code as easily as altered files.
"""
import base64
import hashlib
import pathlib

import pytest

import frame_prep_browser_support as fp
import skypane_fw_image as fw_image
from server.firmware import frame_set
from server.firmware import image as firmware_image

pytestmark = pytest.mark.browser

PUBKEY = pathlib.Path(__file__).resolve().parents[2] / "firmware" / "signing" / (
    "skypane-signing-pubkey.pem")
FILE_NAMES = ("bootloader", "partition_table", "ota_data", "app")
ESP32_C3_CHIP_ID = 5

_CALL_JS = """async ({ name, args }) => {
  const plan = await import("/static/frame-prep/plan.js");
  const bytes = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
  const decoded = args.map((arg) =>
    arg && arg.__bytes !== undefined ? bytes(arg.__bytes) : arg);
  return await plan[name](...decoded);
}"""

_PLAN_JS = """async ({ manifest, files, image }) => {
  const plan = await import("/static/frame-prep/plan.js");
  const bytes = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
  const decoded = {};
  for (const [name, text] of Object.entries(files)) decoded[name] = bytes(text);
  const hex = (data) => Array.from(data, (b) => b.toString(16).padStart(2, "0")).join("");
  const result = plan.buildWritePlan(manifest, decoded, bytes(image));
  if (!result.ok) return result;
  const regions = [];
  for (const region of result.regions) {
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", region.data));
    regions.push({
      name: region.name, address: region.address,
      length: region.data.length, sha256: hex(digest),
    });
  }
  return { ok: true, regions };
}"""


def _b64(data):
    return base64.b64encode(data).decode("ascii")


def _bytes_arg(data):
    return {"__bytes": _b64(data)}


@pytest.fixture(scope="module")
def module_server(module_app_server_factory):
    return module_app_server_factory()


@pytest.fixture
def modules(new_context, module_server):
    """A page on which the served modules can be imported by URL."""
    page = new_context().new_page()
    page.goto(module_server.base_url() + "/static/style.css")
    return page


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


def _call(page, name, *args):
    return page.evaluate(_CALL_JS, {"name": name, "args": list(args)})


def _published_manifest(rig):
    return frame_set.manifest(rig.server.state_dir, fp.LIVE_TYPE, fp.RELEASE_TAG)


def _entry(manifest, name):
    return next(entry for entry in manifest["files"] if entry["name"] == name)


def _sample_files():
    return {
        "bootloader": fp.deterministic_bytes("boot", 4096),
        "partition_table": fp.deterministic_bytes("table", 0xC00),
        "ota_data": b"\xff" * 0x2000,
        "app": fw_image.build_image("fw-v0.0.0"),
    }


def _sample_manifest(files):
    """A manifest shaped like the server's, for the given file bytes."""
    offsets = {"bootloader": 0x0, "partition_table": 0x8000, "ota_data": 0xF000, "app": 0x20000}
    return {
        "hardware_type": "test",
        "release": "fw-v0.0.0",
        "files": [
            {"name": name, "offset": offsets[name], "size": len(files[name]),
             "sha256": hashlib.sha256(files[name]).hexdigest()}
            for name in FILE_NAMES],
        "regions": {"secret": {"offset": 0x13000, "size": 0x3000},
                    "nvs": {"offset": 0x9000, "size": 0x6000}},
        "chip": {"family": "esp32s3", "flash_mb": 8},
    }


def _tampered(data):
    out = bytearray(data)
    out[len(out) // 2] ^= 0x01
    return bytes(out)


def _expect_stopped_before_the_port(rig, step):
    page = rig.page
    assert page.locator("#prepare").get_attribute("data-state") == "failed"
    assert page.locator("#prepare").get_attribute("data-step") == step
    assert page.locator("#prepare-alert").is_visible()
    assert page.locator("#prepare-connect").is_disabled()
    assert "requestPort" not in fp.trace(page)
    snapshot = fp.chip_snapshot(page)
    assert snapshot["signals"] == [] and snapshot["writes"] == []
    assert not [r for r in rig.requests if r.method == "POST"]


# ---- hash_before_port -------------------------------------------------------


@pytest.mark.parametrize("name", FILE_NAMES)
def test_hash_before_port_a_file_with_a_flipped_byte_stops_the_flow(start, name):
    rig = start()
    entry = _entry(_published_manifest(rig), name)
    fp.route_file(rig.page, entry["sha256"], _tampered(rig.files[name]))

    fp.open_page(rig, "failed")

    _expect_stopped_before_the_port(rig, "download")


@pytest.mark.parametrize("name", FILE_NAMES)
def test_hash_before_port_a_file_the_server_does_not_serve_stops_the_flow(start, name):
    rig = start()
    entry = _entry(_published_manifest(rig), name)
    fp.route_file(rig.page, entry["sha256"], b"", status=404)

    fp.open_page(rig, "failed")

    _expect_stopped_before_the_port(rig, "download")


def test_hash_before_port_a_file_of_the_wrong_length_stops_the_flow(start):
    rig = start()
    entry = _entry(_published_manifest(rig), "app")
    fp.route_file(rig.page, entry["sha256"], rig.files["app"][:-1])

    fp.open_page(rig, "failed")

    _expect_stopped_before_the_port(rig, "download")


def test_hash_before_port_a_manifest_naming_an_unserved_file_stops_the_flow(start):
    rig = start()

    def invent(manifest):
        _entry(manifest, "bootloader")["sha256"] = "ab" * 32

    fp.route_manifest(rig.page, invent)

    fp.open_page(rig, "failed")

    _expect_stopped_before_the_port(rig, "download")


def test_hash_before_port_untouched_files_reach_the_port_choice(start):
    rig = start()
    fp.open_page(rig)
    assert rig.page.locator("#prepare-connect").is_enabled()
    assert fp.chip_snapshot(rig.page)["signals"] == []


def test_hash_before_port_verify_downloads_names_the_first_difference(modules):
    files = _sample_files()
    manifest = _sample_manifest(files)
    encoded = {name: _bytes_arg(data) for name, data in files.items()}

    def verdict(changed):
        merged = {**encoded, **changed}
        return modules.evaluate(
            """async ({ manifest, files }) => {
              const plan = await import("/static/frame-prep/plan.js");
              const bytes = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
              const decoded = {};
              for (const [name, value] of Object.entries(files)) {
                if (value !== null) decoded[name] = bytes(value.__bytes);
              }
              return await plan.verifyDownloads(manifest, decoded);
            }""", {"manifest": manifest, "files": merged})

    assert verdict({}) == {"ok": True}
    assert verdict({"ota_data": _bytes_arg(_tampered(files["ota_data"]))}) == {
        "ok": False, "code": "hash_mismatch", "name": "ota_data"}
    assert verdict({"app": _bytes_arg(files["app"][:-4])}) == {
        "ok": False, "code": "size_mismatch", "name": "app"}
    assert verdict({"partition_table": None}) == {
        "ok": False, "code": "missing_file", "name": "partition_table"}


# ---- signing_key ------------------------------------------------------------


def test_signing_key_constant_equals_the_committed_public_key(modules):
    served = modules.evaluate(
        """async () => (await import("/static/frame-prep/signing-key.js")).PUBLIC_MODULUS_HEX""")
    committed = firmware_image.load_public_key_modulus(str(PUBKEY))
    assert served == committed.hex().upper()
    assert len(committed) == 384


_SIGNATURE_CASES = (
    pytest.param(lambda: fw_image.build_image("fw-v1.2.2"), {"ok": True}, id="committed-key"),
    pytest.param(
        lambda: fw_image.build_image("fw-v1.2.2", modulus=fw_image.other_modulus()),
        {"ok": False, "code": "foreign_key"}, id="another-key"),
    pytest.param(
        lambda: fw_image.build_image("fw-v1.2.2", signed=False),
        {"ok": False, "code": "unsigned"}, id="unsigned"),
    pytest.param(
        lambda: fw_image.build_image("fw-v1.2.2", corrupt="truncate"),
        {"ok": False, "code": "truncated"}, id="truncated-sector"),
    pytest.param(
        lambda: fw_image.build_image("fw-v1.2.2")[:300],
        {"ok": False, "code": "truncated"}, id="truncated-body"),
    pytest.param(
        lambda: fw_image.build_image("fw-v1.2.2", corrupt="signature_digest"),
        {"ok": False, "code": "bad_digest"}, id="digest-not-of-the-image"),
    pytest.param(
        lambda: fw_image.build_image("fw-v1.2.2", corrupt="magic"),
        {"ok": False, "code": "not_an_image"}, id="not-an-image"),
    pytest.param(lambda: b"\x00" * 64, {"ok": False, "code": "not_an_image"}, id="tiny"),
)


@pytest.mark.parametrize("build, expected", _SIGNATURE_CASES)
def test_signing_key_check_signature_judges_the_signature_sector(modules, build, expected):
    assert _call(modules, "checkSignature", _bytes_arg(build())) == expected


def test_signing_key_check_signature_agrees_with_the_server_parser(modules):
    """The browser reads the sector as server/firmware/image.py does: the
    modulus it compares is the one the server's parser extracts."""
    data = fw_image.build_image("fw-v1.2.2", modulus=fw_image.other_modulus())
    parsed = firmware_image.parse_app_image(data)
    assert parsed.modulus == fw_image.other_modulus()
    assert _call(modules, "checkSignature", _bytes_arg(data))["code"] == "foreign_key"
    ours = firmware_image.parse_app_image(fw_image.build_image("fw-v1.2.2"))
    assert ours.modulus == firmware_image.load_public_key_modulus(str(PUBKEY))


def _route_replacement_app(rig, image):
    """Serve `image` as the release's app image, with a manifest that
    describes it: what a registry holding another build would publish."""
    sha = hashlib.sha256(image).hexdigest()

    def swap(manifest):
        entry = _entry(manifest, "app")
        entry["sha256"], entry["size"] = sha, len(image)

    fp.route_manifest(rig.page, swap)
    fp.route_file(rig.page, sha, image)


def test_signing_key_a_release_signed_with_another_key_stops_before_the_port(start):
    rig = start()
    _route_replacement_app(
        rig, fw_image.build_image("fw-v1.2.2", modulus=fw_image.other_modulus()))

    fp.open_page(rig, "failed")

    _expect_stopped_before_the_port(rig, "signature")


def test_signing_key_an_unsigned_release_stops_before_the_port(start):
    rig = start()
    _route_replacement_app(rig, fw_image.build_image("fw-v1.2.2", signed=False))

    fp.open_page(rig, "failed")

    _expect_stopped_before_the_port(rig, "signature")


def test_signing_key_the_same_route_with_the_committed_key_is_accepted(start):
    """Control for the two tests above: the replacement mechanism alone does
    not stop the flow; only the key does."""
    rig = start()
    _route_replacement_app(rig, fw_image.build_image("fw-v1.2.3"))

    fp.open_page(rig)

    assert rig.page.locator("#prepare-connect").is_enabled()


# ---- board_guard ------------------------------------------------------------


@pytest.mark.parametrize("found, expected", (
    ({"family": "esp32s3", "flashMb": 8}, {"ok": True}),
    ({"family": "esp32c3", "flashMb": 8}, {"ok": False, "code": "wrong_chip"}),
    ({"family": None, "flashMb": 8}, {"ok": False, "code": "wrong_chip"}),
    ({"family": "esp32s3", "flashMb": 4}, {"ok": False, "code": "wrong_flash"}),
    ({"family": "esp32s3", "flashMb": 16}, {"ok": True}),
    ({"family": "esp32s3", "flashMb": 32}, {"ok": True}),
    ({"family": "esp32s3", "flashMb": None}, {"ok": False, "code": "wrong_flash"}),
))
def test_board_guard_check_board_table(modules, found, expected):
    assert _call(modules, "checkBoard", {"family": "esp32s3", "flash_mb": 8}, found) == expected


def _expect_board_refused(rig, wording):
    page = rig.page
    assert page.locator("#prepare").get_attribute("data-state") == "refused"
    assert page.locator("#prepare").get_attribute("data-step") == "board"
    assert wording in page.locator("#prepare-alert").inner_text()
    assert page.locator("#prepare-go").is_disabled()
    assert page.locator("#prepare-address-row").is_hidden()
    assert fp.chip_snapshot(page)["writes"] == []
    trace = fp.trace(page)
    assert "fetch POST /fleet/prepare/check" not in trace
    assert "fetch POST /fleet/prepare/commit" not in trace
    assert fp.run_resets(page) == 1, "the chip was restarted into its application"
    assert fp.closes(page) == 1
    assert fp.port_is_closed(page)
    assert fp.pending_rows(rig.server.state_dir, fp.CHIP_MAC) == []
    assert page.locator("#prepare-connect").is_enabled()


def test_board_guard_another_chip_family_is_refused_before_anything_else(start):
    rig = start(chipId=ESP32_C3_CHIP_ID)
    fp.open_page(rig)

    assert fp.choose_port(rig, "refused") == "refused"

    _expect_board_refused(rig, "not an ESP32-S3")


def test_board_guard_a_smaller_flash_is_refused(start):
    rig = start(flashMb=4)
    fp.open_page(rig)

    assert fp.choose_port(rig, "refused") == "refused"

    _expect_board_refused(rig, "smaller")


def test_board_guard_a_larger_flash_than_the_image_declares_goes_on(start):
    rig = start(flashMb=16)
    fp.open_page(rig)

    assert fp.choose_port(rig, "ready") == "ready"


def test_board_guard_the_matching_board_goes_on_to_the_server_check(start):
    rig = start()
    fp.open_page(rig)

    assert fp.choose_port(rig, "ready") == "ready"

    assert "fetch POST /fleet/prepare/check" in fp.trace(rig.page)


# ---- write_plan -------------------------------------------------------------


def _plan(modules, manifest, files, image):
    return modules.evaluate(_PLAN_JS, {
        "manifest": manifest,
        "files": {name: _b64(data) for name, data in files.items()},
        "image": _b64(image)})


def test_write_plan_is_in_order_at_the_manifest_offsets_with_its_lengths(modules):
    files = _sample_files()
    manifest = _sample_manifest(files)
    image = fp.deterministic_bytes("secret-image", 0x3000)

    result = _plan(modules, manifest, files, image)

    assert result["ok"] is True
    assert [region["name"] for region in result["regions"]] == [
        "bootloader", "partition_table", "ota_data", "app", "nvs", "secret"]
    by_name = {region["name"]: region for region in result["regions"]}
    for name in FILE_NAMES:
        entry = _entry(manifest, name)
        assert by_name[name]["address"] == entry["offset"]
        assert by_name[name]["length"] == entry["size"]
        assert by_name[name]["sha256"] == entry["sha256"]
    assert by_name["nvs"]["address"] == 0x9000 and by_name["nvs"]["length"] == 0x6000
    assert by_name["nvs"]["sha256"] == hashlib.sha256(b"\xff" * 0x6000).hexdigest()
    assert by_name["secret"]["address"] == 0x13000 and by_name["secret"]["length"] == 0x3000
    assert by_name["secret"]["sha256"] == hashlib.sha256(image).hexdigest()


def test_write_plan_follows_the_manifest_not_fixed_numbers(modules):
    files = _sample_files()
    manifest = _sample_manifest(files)
    manifest["files"][3]["offset"] = 0x40000
    manifest["regions"]["nvs"] = {"offset": 0x9000, "size": 0x2000}
    manifest["regions"]["secret"] = {"offset": 0x30000, "size": 0x1000}
    image = fp.deterministic_bytes("secret-image", 0x1000)

    result = _plan(modules, manifest, files, image)

    by_name = {region["name"]: region for region in result["regions"]}
    assert by_name["app"]["address"] == 0x40000
    assert (by_name["nvs"]["address"], by_name["nvs"]["length"]) == (0x9000, 0x2000)
    assert (by_name["secret"]["address"], by_name["secret"]["length"]) == (0x30000, 0x1000)


def _mutated(change):
    files = _sample_files()
    manifest = _sample_manifest(files)
    change(manifest, files)
    return manifest, files


def _app_at(offset):
    def change(manifest, _files):
        manifest["files"][3]["offset"] = offset
    return change


def _nvs_past_the_end(manifest, _files):
    manifest["regions"]["nvs"]["offset"] = 8 * 1024 * 1024 - 0x1000


def _nvs_over_table(manifest, _files):
    manifest["regions"]["nvs"]["offset"] = 0x8800


def _secret_over_app(manifest, _files):
    manifest["regions"]["secret"]["offset"] = manifest["files"][3]["offset"] + 0x10


def _short_file(manifest, files):
    files["bootloader"] = files["bootloader"][:-4]


def _file_not_given(_manifest, files):
    del files["ota_data"]


def _no_nvs_region(manifest, _files):
    del manifest["regions"]["nvs"]


@pytest.mark.parametrize("change, code, name", (
    (_app_at(0x8800), "overlap", None),
    (_nvs_over_table, "overlap", None),
    (_secret_over_app, "overlap", None),
    (_app_at(8 * 1024 * 1024 - 16), "out_of_flash", "app"),
    (_nvs_past_the_end, "out_of_flash", "nvs"),
    (_short_file, "bad_length", "bootloader"),
    (_file_not_given, "missing_file", "ota_data"),
    (_no_nvs_region, "missing_region", "nvs"),
))
def test_write_plan_refuses_a_layout_that_cannot_be_written_safely(modules, change, code, name):
    manifest, files = _mutated(change)
    image = fp.deterministic_bytes("secret-image", 0x3000)

    result = _plan(modules, manifest, files, image)

    assert result["ok"] is False
    assert result["code"] == code
    if name is not None:
        assert result["name"] == name
    assert "regions" not in result


def test_write_plan_refuses_a_secret_image_of_the_wrong_length(modules):
    files = _sample_files()
    manifest = _sample_manifest(files)

    result = _plan(modules, manifest, files, fp.deterministic_bytes("short", 0x2000))

    assert result == {"ok": False, "code": "bad_length", "name": "secret"}


def test_write_plan_the_real_published_manifest_is_accepted(start):
    """The layout the server publishes passes the browser's own check."""
    rig = start()
    manifest = _published_manifest(rig)
    fp.open_page(rig)
    result = rig.page.evaluate(_PLAN_JS, {
        "manifest": manifest,
        "files": {name: _b64(data) for name, data in rig.files.items()},
        "image": _b64(b"\x00" * manifest["regions"]["secret"]["size"])})
    assert result["ok"] is True
    assert [region["name"] for region in result["regions"]] == [
        "bootloader", "partition_table", "ota_data", "app", "nvs", "secret"]
