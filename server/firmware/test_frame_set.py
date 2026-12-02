# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests for server/firmware/frame_set.py: importing the boot files
of a release, the manifest the console flashes from, the exact-hash file
lookup and the picker listing.

Every assertion is about return values and files on disk. The partition table
is the real one published with release fw-v1.2.2; its expected offsets are read
from firmware/partitions.csv as data.
"""
import hashlib
import json
import os
from pathlib import Path

import pytest

import skypane_frame_set as built
from server import hardware
from server.firmware import frame_set
from server.firmware import registry
from skypane_fw_image import build_image

TAG = "fw-v1.2.2"
NEWER_TAG = "fw-v1.3.0"
BENCH_TAG = "fw-v1.4.0"
PARTITIONS_CSV = Path(__file__).resolve().parents[2] / "firmware" / "partitions.csv"
SECOND = hardware.EVALUATION_KEY
LIVE = hardware.LEGACY_KEY


@pytest.fixture
def second_on(monkeypatch):
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")


def _csv_regions():
    """Offset and size of every partition in firmware/partitions.csv."""
    rows = {}
    for line in PARTITIONS_CSV.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        cells = [c.strip() for c in line.split(",")]
        if cells[3]:
            rows[cells[0]] = {"offset": int(cells[3], 16), "size": int(cells[4], 16)}
    return rows


def _publish_for(state, tag, hardware_type, bench=False):
    state.mkdir(exist_ok=True)
    image = build_image(tag)
    path = state / ("%s-%s.bin" % (hardware_type, tag))
    path.write_bytes(image)
    manifest = {
        "version": tag,
        "sha256": hashlib.sha256(image).hexdigest(),
        "size": len(image),
        "released_at": "2026-12-01",
        "commit": "a" * 40,
        "notes": [],
        "hardware_type": hardware_type,
    }
    outcome = registry.publish_release(
        str(state), manifest, str(path), bench=bench, hardware_type=hardware_type
    )
    assert outcome == "added"
    return manifest


def _source(tmp_path, tag=TAG, **overrides):
    return built.write_tag_dir(tmp_path / ("src-" + tag), tag, **overrides)


def _import(state, tmp_path, tag=TAG, hardware_type=LIVE, **overrides):
    source = _source(tmp_path, tag, **overrides)
    return frame_set.import_frame_set(str(state), hardware_type, tag, str(source))


def _store_listing(state):
    store = state / "firmware" / "frame-set"
    return sorted(p.name for p in store.iterdir()) if store.is_dir() else []


def _release_with_set(state, tmp_path, tag=TAG, hardware_type=LIVE):
    _publish_for(state, tag, hardware_type)
    assert _import(state, tmp_path, tag, hardware_type) == "added"


def test_real_table_offsets_equal_the_partition_csv(tmp_path):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path)

    csv = _csv_regions()
    entry = frame_set.load_sets(str(state))[LIVE][TAG]
    assert entry["regions"]["secret"] == {"offset": 0x13000, "size": 0x3000}
    assert entry["regions"]["nvs"] == {"offset": 0x9000, "size": 0x6000}
    assert entry["regions"]["otadata"] == {"offset": 0xF000, "size": 0x2000}
    assert entry["regions"]["factory"] == {"offset": 0x20000, "size": 0x250000}
    for name in ("nvs", "otadata", "secret", "factory"):
        assert entry["regions"][name] == csv[name]


def test_real_table_is_the_published_three_kib_file():
    data = built.real_partition_table()
    assert len(data) == 3072
    regions = frame_set.parse_partition_table(data)
    assert set(regions) == {"nvs", "otadata", "secret", "factory"}


@pytest.mark.parametrize("how", built.CORRUPT_TABLE_VARIANTS)
def test_tampered_table_is_refused_and_nothing_is_stored(tmp_path, how):
    state = tmp_path / "state"
    _publish_for(state, TAG, LIVE)
    table = built.corrupt_table(built.real_partition_table(), how)

    with pytest.raises(frame_set.FrameSetError) as excinfo:
        _import(state, tmp_path, table=table)

    assert str(excinfo.value)
    assert _store_listing(state) == []
    assert not (state / "firmware" / "frame-sets.json").exists()


def test_tampered_table_message_is_fixed_text(tmp_path):
    state = tmp_path / "state"
    table = built.corrupt_table(built.real_partition_table(), "flip_md5_byte")
    errors = []
    for _ in range(2):
        with pytest.raises(frame_set.FrameSetError) as excinfo:
            _import(state, tmp_path, table=table)
        errors.append(str(excinfo.value))
    assert errors[0] == errors[1]
    assert "0x" not in errors[0] and str(tmp_path) not in errors[0]


@pytest.mark.parametrize(
    "overrides",
    [
        {"bootloader": b"\x00" + built.bootloader_bytes()[1:]},
        {"bootloader": built.bootloader_bytes(chip_id=5)},
        {"bootloader": built.bootloader_bytes(flash_size_nibble=0xA)},
        {"bootloader": built.bootloader_bytes(flash_size_nibble=0x1)},
        {"bootloader": b"\xe9" * 8},
        {"bootloader": built.bootloader_bytes(size=0x8001)},
        {"ota_data": b"\xff" * 0x1FFF},
        {"ota_data": b"\xff" * 0x1FFF + b"\x00"},
    ],
    ids=[
        "bad_magic", "other_chip", "unknown_flash_size", "flash_too_small",
        "short_header", "oversized", "short_ota_data", "written_ota_data",
    ],
)
def test_bad_boot_files_are_refused(tmp_path, overrides):
    state = tmp_path / "state"
    with pytest.raises(frame_set.FrameSetError):
        _import(state, tmp_path, **overrides)
    assert _store_listing(state) == []


def _real(name, **fields):
    return built.table_with_entry(built.real_partition_table(), name, **fields)


@pytest.mark.parametrize(
    "table",
    [
        _real(b"secret", size=0x2000),
        _real(b"secret", subtype=0x00),
        _real(b"secret", ptype=0x00),
        _real(b"nvs", subtype=0x01),
        _real(b"nvs", ptype=0x00),
        _real(b"otadata", subtype=0x02),
        _real(b"factory", ptype=0x01),
        _real(b"factory", subtype=0x10),
        # a partition the console never touches still must not overlap
        _real(b"ota_0", offset=0x20000),
        _real(b"phy_init", offset=0x12000, size=0x2000),
        _real(b"phy_init", size=0x1001),
        _real(b"ota_1", offset=0xC00000),
        _real(b"factory", offset=0x8000),
    ],
    ids=[
        "secret_too_small", "secret_not_nvs", "secret_not_data", "nvs_not_nvs",
        "nvs_not_data", "otadata_not_ota", "factory_not_app", "factory_not_factory",
        "other_overlaps_factory", "other_overlaps_other", "other_unaligned",
        "other_outside_flash", "factory_inside_the_boot_area",
    ],
)
def test_validation_refuses_a_table_that_cannot_be_flashed(tmp_path, table):
    state = tmp_path / "state"
    with pytest.raises(frame_set.FrameSetError):
        _import(state, tmp_path, table=table)
    assert _store_listing(state) == []
    assert not (state / "firmware" / "frame-sets.json").exists()


def test_validation_takes_the_flash_size_from_the_bootloader_header(tmp_path):
    """The real table ends past 4 MB: a bootloader that declares 4 MB is refused
    because a partition that is not one of the console's four goes past it."""
    state = tmp_path / "state"
    with pytest.raises(frame_set.FrameSetError):
        _import(state, tmp_path, bootloader=built.bootloader_bytes(flash_size_nibble=0x2))
    assert _import(state, tmp_path, bootloader=built.bootloader_bytes(flash_size_nibble=0x3)) == "added"


def test_missing_and_symlinked_source_files_are_refused(tmp_path):
    state = tmp_path / "state"
    source = _source(tmp_path)
    (source / ("ota_data_initial-%s.bin" % TAG)).unlink()
    with pytest.raises(frame_set.FrameSetError):
        frame_set.import_frame_set(str(state), LIVE, TAG, str(source))

    real = tmp_path / "elsewhere.bin"
    real.write_bytes(built.ota_data_bytes())
    (source / ("ota_data_initial-%s.bin" % TAG)).symlink_to(real)
    with pytest.raises(frame_set.FrameSetError):
        frame_set.import_frame_set(str(state), LIVE, TAG, str(source))
    assert _store_listing(state) == []


@pytest.mark.parametrize("tag", ["v1.2.2", "fw-v1.2.2-bench1", "fw-v01.2.2", "../fw-v1.2.2", ""])
def test_import_refuses_a_name_that_is_not_a_release_tag(tmp_path, tag):
    source = _source(tmp_path)
    with pytest.raises(frame_set.FrameSetError):
        frame_set.import_frame_set(str(tmp_path / "state"), LIVE, tag, str(source))


def test_import_refuses_an_unavailable_or_simulated_type(tmp_path, monkeypatch):
    source = _source(tmp_path)
    for hardware_type in (SECOND, hardware.SIM_CLONE_KEY, "nope", None):
        with pytest.raises(frame_set.FrameSetError):
            frame_set.import_frame_set(str(tmp_path / "state"), hardware_type, TAG, str(source))
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    with pytest.raises(frame_set.FrameSetError):
        frame_set.import_frame_set(str(tmp_path / "state"), hardware.SIM_CLONE_KEY, TAG, str(source))


def test_stored_once_for_two_hardware_types(tmp_path, second_on):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path, TAG, LIVE)
    _release_with_set(state, tmp_path, TAG, SECOND)

    assert len(_store_listing(state)) == 3
    document = json.loads((state / "firmware" / "frame-sets.json").read_text())
    assert set(document["sets"]) == {LIVE, SECOND}
    assert set(document["sets"][LIVE]) == {TAG} == set(document["sets"][SECOND])
    for name in _store_listing(state):
        data = (state / "firmware" / "frame-set" / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() + ".bin" == name


def test_import_is_idempotent_and_a_registered_set_is_immutable(tmp_path):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path)
    before = (state / "firmware" / "frame-sets.json").read_bytes()

    assert _import(state, tmp_path) == "exists"
    assert (state / "firmware" / "frame-sets.json").read_bytes() == before

    other = built.bootloader_bytes(size=8192)
    with pytest.raises(frame_set.FrameSetError):
        _import(state, tmp_path, bootloader=other)
    assert (state / "firmware" / "frame-sets.json").read_bytes() == before
    assert len(_store_listing(state)) == 3


def test_a_damaged_stored_file_is_repaired_by_the_next_import(tmp_path):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path)
    victim = state / "firmware" / "frame-set" / _store_listing(state)[0]
    good = victim.read_bytes()
    victim.write_bytes(good[:-1] + b"?")

    assert _import(state, tmp_path) == "exists"
    assert victim.read_bytes() == good


def test_an_unreadable_document_stops_an_import_instead_of_being_replaced(tmp_path):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path)
    document = state / "firmware" / "frame-sets.json"
    document.write_text("{not json")

    with pytest.raises(frame_set.FrameSetError):
        _import(state, tmp_path, tag=NEWER_TAG)
    assert document.read_text() == "{not json"
    assert frame_set.load_sets(str(state)) == {}


def test_the_document_survives_registry_rewrites(tmp_path):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path)
    before = frame_set.load_sets(str(state))

    _publish_for(state, NEWER_TAG, LIVE)
    registry.schedule_release(str(state), NEWER_TAG, running_version=TAG)

    assert frame_set.load_sets(str(state)) == before
    assert frame_set.manifest(str(state), LIVE, TAG) is not None


def test_manifest_shape(tmp_path):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path)
    app = registry.load_registry(str(state), LIVE)["releases"][0]
    csv = _csv_regions()

    result = frame_set.manifest(str(state), LIVE, TAG)

    assert result["hardware_type"] == LIVE
    assert result["release"] == TAG
    by_name = {f["name"]: f for f in result["files"]}
    assert [f["name"] for f in result["files"]] == ["bootloader", "partition_table", "ota_data", "app"]
    boot = built.bootloader_bytes()
    assert by_name["bootloader"] == {
        "name": "bootloader", "offset": 0x0, "size": len(boot),
        "sha256": hashlib.sha256(boot).hexdigest(),
    }
    table = built.real_partition_table()
    assert by_name["partition_table"] == {
        "name": "partition_table", "offset": 0x8000, "size": 3072,
        "sha256": hashlib.sha256(table).hexdigest(),
    }
    assert by_name["ota_data"]["offset"] == csv["otadata"]["offset"]
    assert by_name["ota_data"]["size"] == 8192
    assert by_name["ota_data"]["sha256"] == hashlib.sha256(built.ota_data_bytes()).hexdigest()
    assert by_name["app"] == {
        "name": "app", "offset": csv["factory"]["offset"],
        "size": app["size"], "sha256": app["sha256"],
    }
    assert result["regions"] == {
        "secret": csv["secret"], "nvs": csv["nvs"],
    }
    assert result["chip"] == {"family": "esp32s3", "flash_mb": 8}


def test_manifest_reads_the_flash_size_from_the_bootloader_header(tmp_path):
    state = tmp_path / "state"
    _publish_for(state, TAG, LIVE)
    assert _import(state, tmp_path, bootloader=built.bootloader_bytes(flash_size_nibble=0x4)) == "added"
    assert frame_set.manifest(str(state), LIVE, TAG)["chip"]["flash_mb"] == 16


def test_manifest_scope(tmp_path, second_on):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path)
    # a bench release with a release-shaped tag and a complete frame set
    _publish_for(state, BENCH_TAG, LIVE, bench=True)
    _import(state, tmp_path, BENCH_TAG)
    # a frame set whose release was never published
    _import(state, tmp_path, NEWER_TAG)

    assert frame_set.manifest(str(state), LIVE, TAG) is not None
    assert frame_set.manifest(str(state), LIVE, "fw-v9.9.9") is None
    assert frame_set.manifest(str(state), LIVE, BENCH_TAG) is None
    assert frame_set.manifest(str(state), LIVE, NEWER_TAG) is None
    assert frame_set.manifest(str(state), SECOND, TAG) is None
    assert frame_set.manifest(str(state), "nope", TAG) is None
    assert frame_set.manifest(str(state), LIVE, "../x") is None
    assert frame_set.manifest(str(state), LIVE, None) is None


def test_manifest_is_none_when_a_stored_file_is_missing(tmp_path):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path)
    boot_hash = frame_set.load_sets(str(state))[LIVE][TAG]["bootloader"]["sha256"]
    os.unlink(state / "firmware" / "frame-set" / (boot_hash + ".bin"))
    assert frame_set.manifest(str(state), LIVE, TAG) is None

    _release_with_set(state, tmp_path, NEWER_TAG)
    app_hash = registry.load_registry(str(state), LIVE)["releases"][-1]["sha256"]
    os.unlink(state / "firmware" / (app_hash + ".bin"))
    assert frame_set.manifest(str(state), LIVE, NEWER_TAG) is None


def test_manifest_follows_the_gate_of_the_second_type(tmp_path, monkeypatch):
    state = tmp_path / "state"
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    _release_with_set(state, tmp_path, TAG, SECOND)
    assert frame_set.manifest(str(state), SECOND, TAG) is not None

    monkeypatch.delenv(hardware.SECOND_ENV_VAR)
    assert frame_set.manifest(str(state), SECOND, TAG) is None


def test_file_path_allow_list(tmp_path):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path)
    _publish_for(state, BENCH_TAG, LIVE, bench=True)
    _import(state, tmp_path, BENCH_TAG)
    bench_app = registry.load_registry(str(state), LIVE)["releases"][-1]["sha256"]
    stray = tmp_path / "stray.bin"
    stray.write_bytes(b"stray")
    stray_hash = hashlib.sha256(b"stray").hexdigest()
    (state / "firmware" / (stray_hash + ".bin")).write_bytes(b"stray")
    result = frame_set.manifest(str(state), LIVE, TAG)

    for item in result["files"]:
        path = frame_set.file_path(str(state), item["sha256"])
        assert path is not None and os.path.isfile(path)
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == item["sha256"]

    hostile = [
        "0" * 64,
        stray_hash,
        bench_app,
        result["files"][0]["sha256"].upper(),
        result["files"][0]["sha256"][:63],
        result["files"][0]["sha256"] + "\n",
        result["files"][0]["sha256"] + ".bin",
        "../" + result["files"][0]["sha256"],
        result["files"][0]["sha256"] + "?x=1",
        "/etc/passwd",
        "..",
        "",
        None,
        b"x",
        7,
    ]
    for name in hostile:
        assert frame_set.file_path(str(state), name) is None, name


def test_file_path_does_not_serve_the_app_of_a_release_without_a_frame_set(tmp_path):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path)
    manifest = _publish_for(state, NEWER_TAG, LIVE)
    assert frame_set.file_path(str(state), manifest["sha256"]) is None


def test_file_path_follows_the_gate_of_the_second_type(tmp_path, monkeypatch):
    state = tmp_path / "state"
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    manifest = _publish_for(state, TAG, SECOND)
    _import(state, tmp_path, TAG, SECOND)
    assert frame_set.file_path(str(state), manifest["sha256"]) is not None

    monkeypatch.delenv(hardware.SECOND_ENV_VAR)
    assert frame_set.file_path(str(state), manifest["sha256"]) is None


def test_available_releases_lists_only_complete_non_bench_releases_newest_first(tmp_path):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path, TAG)
    _release_with_set(state, tmp_path, NEWER_TAG)
    _publish_for(state, "fw-v1.5.0", LIVE)  # no frame set
    _publish_for(state, BENCH_TAG, LIVE, bench=True)
    _import(state, tmp_path, BENCH_TAG)  # frame set but bench
    _import(state, tmp_path, "fw-v1.6.0")  # frame set but never published

    listing = frame_set.available_releases(str(state))

    assert list(listing) == [LIVE]
    assert [r["version"] for r in listing[LIVE]] == [NEWER_TAG, TAG]
    newest = listing[LIVE][0]
    assert newest["released_at"] == "2026-12-01"
    assert newest["sha256"] == registry.load_registry(str(state), LIVE)["releases"][1]["sha256"]


def test_available_releases_lists_the_second_type_only_when_its_gate_is_on(tmp_path, monkeypatch):
    state = tmp_path / "state"
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    _release_with_set(state, tmp_path, TAG, LIVE)
    _release_with_set(state, tmp_path, TAG, SECOND)

    on = frame_set.available_releases(str(state))
    assert [r["version"] for r in on[SECOND]] == [TAG]
    assert [r["version"] for r in on[LIVE]] == [TAG]

    monkeypatch.delenv(hardware.SECOND_ENV_VAR)
    off = frame_set.available_releases(str(state))
    assert list(off) == [LIVE]


def test_available_releases_never_lists_a_simulated_type(tmp_path, monkeypatch):
    state = tmp_path / "state"
    _release_with_set(state, tmp_path)
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    listing = frame_set.available_releases(str(state))
    assert hardware.SIM_CLONE_KEY not in listing
    assert hardware.SIM_LANDSCAPE_KEY not in listing
    assert [r["version"] for r in listing[LIVE]] == [TAG]


def test_available_releases_is_empty_for_a_fresh_state_directory(tmp_path):
    assert frame_set.available_releases(str(tmp_path / "nothing")) == {LIVE: []}


# --- import for every type that has a release of the tag -----------------------


def _for_tag(state, tmp_path, tag=TAG):
    source = _source(tmp_path, tag)
    return frame_set.import_for_tag(str(state), tag, str(source))


def test_import_for_tag_covers_every_type_with_a_registered_release(tmp_path, second_on):
    state = tmp_path / "state"
    _publish_for(state, TAG, LIVE)
    _publish_for(state, TAG, SECOND)

    assert _for_tag(state, tmp_path) == [(LIVE, "added", None), (SECOND, "added", None)]
    assert _for_tag(state, tmp_path) == [(LIVE, "exists", None), (SECOND, "exists", None)]


def test_import_for_tag_skips_types_without_a_release_and_bench_releases(tmp_path, second_on):
    state = tmp_path / "state"
    _publish_for(state, TAG, LIVE)
    _publish_for(state, BENCH_TAG, SECOND, bench=True)

    assert _for_tag(state, tmp_path) == [(LIVE, "added", None)]
    assert _for_tag(state, tmp_path, BENCH_TAG) == []


def test_import_for_tag_reports_a_refusal_with_fixed_text_and_goes_on(tmp_path, second_on):
    state = tmp_path / "state"
    _publish_for(state, TAG, LIVE)
    _publish_for(state, TAG, SECOND)
    source = _source(tmp_path, ota_data=b"\x00" * 0x2000)

    results = frame_set.import_for_tag(str(state), TAG, str(source))

    assert [r[0] for r in results] == [LIVE, SECOND]
    assert all(r[1] is None and r[2] for r in results)
    assert all(str(tmp_path) not in r[2] for r in results)
    assert _store_listing(state) == []


def test_boot_files_state_tells_none_partial_and_complete(tmp_path):
    source = _source(tmp_path)
    assert frame_set.boot_files_state(str(source), TAG) == "complete"
    (source / ("partition-table-%s.bin" % TAG)).unlink()
    assert frame_set.boot_files_state(str(source), TAG) == "partial"
    (source / ("bootloader-%s.bin" % TAG)).unlink()
    (source / ("ota_data_initial-%s.bin" % TAG)).unlink()
    assert frame_set.boot_files_state(str(source), TAG) == "none"
