# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests for companion/theme_preview.py's on-disk cache
(atomic writes, stale-signature pruning, a file-count bound) and for
companion/illustration_normalize.py's bounded in-memory cache.

Every fixture is `tmp_path`; no companion app server is started - these
are pure-function tests against the two cache modules directly, not an
HTTP round trip.
"""
import dataclasses
import os
import re
import threading

import pytest
from PIL import Image, ImageChops

from companion import illustration_normalize, theme_preview
from server import frame_window, hardware
from server.plane import illustrations


def _listing(directory):
    return os.listdir(directory)


def _pngs(directory):
    return [name for name in _listing(directory) if name.endswith(".png")]


def _tmp_leftovers(directory):
    return [name for name in _listing(directory) if name.endswith(".tmp")]


def test_concurrent_cold_preview_writes_one_file_no_tmp_leftover(tmp_path, monkeypatch):
    state_dir = str(tmp_path)
    barrier = threading.Barrier(2, timeout=5)
    fixed_bytes = b"fixed-preview-bytes"

    def fake_preview_png_bytes(theme_id, live_event=None, layout=None, state_dir=None):
        barrier.wait()
        return fixed_bytes

    monkeypatch.setattr(theme_preview, "preview_png_bytes", fake_preview_png_bytes)

    results = []
    errors = []

    def worker():
        try:
            results.append(theme_preview.cached_preview_bytes(state_dir, "white"))
        except Exception as exc:  # collected, never swallowed
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)
        assert not t.is_alive()

    assert not errors, "worker exception(s): %r" % (errors,)
    assert results == [fixed_bytes, fixed_bytes]

    directory = theme_preview.cache_dir(state_dir)
    matching = [name for name in _pngs(directory) if name.startswith("white-sample-")]
    assert len(matching) == 1, "expected exactly one white-sample-*.png, got %r" % (matching,)
    assert _tmp_leftovers(directory) == []


def test_stale_signature_pruned_unrelated_files_kept(tmp_path, monkeypatch):
    state_dir = str(tmp_path)
    directory = theme_preview.cache_dir(state_dir)
    os.makedirs(directory, exist_ok=True)

    real_sig = theme_preview.preview_signature("white", None)
    stale_sig = "0" * 12 if real_sig != "0" * 12 else "1" * 12
    stale_name = "white-sample-classic-%s.png" % stale_sig
    other_event_name = "white-5-classic-%s.png" % theme_preview.preview_signature("white", 5)
    other_theme_name = "black-sample-classic-%s.png" % theme_preview.preview_signature("black", None)

    for name in (stale_name, other_event_name, other_theme_name):
        with open(os.path.join(directory, name), "wb") as fh:
            fh.write(b"stale-or-unrelated")

    monkeypatch.setattr(theme_preview, "preview_png_bytes", lambda theme_id, live_event=None, layout=None, state_dir=None: b"new-render")
    result = theme_preview.cached_preview_bytes(state_dir, "white")

    assert result == b"new-render"
    remaining = set(_listing(directory))
    assert stale_name not in remaining, "stale same-theme-and-event file was not pruned"
    assert other_event_name in remaining, "a different live-event file was wrongly pruned"
    assert other_theme_name in remaining, "a different theme's file was wrongly pruned"
    real_path = theme_preview.cache_path(state_dir, "white")
    assert os.path.exists(real_path)


def test_cache_bound_evicts_oldest_first(tmp_path, monkeypatch):
    state_dir = str(tmp_path)
    directory = theme_preview.cache_dir(state_dir)
    os.makedirs(directory, exist_ok=True)

    prefill_count = theme_preview.THEME_PREVIEW_CACHE_MAX_FILES + 5
    prefill_names = []
    for i in range(prefill_count):
        name = "dummy-%04d.png" % i
        path = os.path.join(directory, name)
        with open(path, "wb") as fh:
            fh.write(b"dummy")
        # Strictly increasing mtimes, oldest first, one second apart so
        # filesystem mtime resolution can never tie two entries.
        os.utime(path, (1_700_000_000 + i, 1_700_000_000 + i))
        prefill_names.append(name)

    monkeypatch.setattr(theme_preview, "preview_png_bytes", lambda theme_id, live_event=None, layout=None, state_dir=None: b"new-render")
    theme_preview.cached_preview_bytes(state_dir, "white")

    remaining_pngs = _pngs(directory)
    assert len(remaining_pngs) == theme_preview.THEME_PREVIEW_CACHE_MAX_FILES

    overflow = prefill_count + 1 - theme_preview.THEME_PREVIEW_CACHE_MAX_FILES
    oldest_removed = prefill_names[:overflow]
    newest_kept = prefill_names[overflow:]
    remaining = set(remaining_pngs)
    for name in oldest_removed:
        assert name not in remaining, "expected the oldest file %r to be evicted" % (name,)
    for name in newest_kept:
        assert name in remaining, "did not expect the newer file %r to be evicted" % (name,)

    real_path = theme_preview.cache_path(state_dir, "white")
    assert os.path.basename(real_path) in remaining, "the file just written must survive its own prune"


def test_cache_hit_does_not_write_or_prune(tmp_path, monkeypatch):
    state_dir = str(tmp_path)
    directory = theme_preview.cache_dir(state_dir)
    os.makedirs(directory, exist_ok=True)

    real_path = theme_preview.cache_path(state_dir, "white")
    seeded_bytes = b"already-cached-bytes"
    with open(real_path, "wb") as fh:
        fh.write(seeded_bytes)

    # A stale file that stale-signature pruning would remove on a miss -
    # its survival is this test's proof that a hit never prunes.
    stale_sig = "0" * 12 if theme_preview.preview_signature("white", None) != "0" * 12 else "1" * 12
    stale_name = "white-sample-classic-%s.png" % stale_sig
    with open(os.path.join(directory, stale_name), "wb") as fh:
        fh.write(b"would-be-pruned-on-a-miss")

    def fail_if_called(theme_id, live_event=None):
        raise AssertionError("preview_png_bytes() must not be called on a cache hit")

    monkeypatch.setattr(theme_preview, "preview_png_bytes", fail_if_called)
    result = theme_preview.cached_preview_bytes(state_dir, "white")

    assert result == seeded_bytes
    assert os.path.exists(os.path.join(directory, stale_name)), "a cache hit must not prune"


def test_normalized_png_cache_maxsize_is_128():
    assert illustration_normalize._cached_normalized_png_bytes.cache_info().maxsize == 128


def test_frame_preview_version_follows_every_input_that_changes_the_pixels():
    """the content address differs for another look, state, size or layout, is stable for the same
    inputs, and a placeholder or unknown value gets none"""
    base = theme_preview.frame_preview_version("white", "departing", "large")
    assert base and base == theme_preview.frame_preview_version("white", "departing", "large")
    assert len({
        base,
        theme_preview.frame_preview_version("band_red_field", "departing", "large"),
        theme_preview.frame_preview_version("white", "arriving", "large"),
        theme_preview.frame_preview_version("white", "departing", "small"),
        theme_preview.frame_preview_version("white", "departing", "large", layout="b"),
    }) == 5
    assert theme_preview.frame_preview_version("__THEME__", "departing", "large") is None
    assert theme_preview.frame_preview_version("white", "empty", "large") is None
    assert "&v=" not in theme_preview.frame_preview_src("__THEME__")
    assert theme_preview.frame_preview_src("white").endswith("&v=%s" % base)


def _replace_artwork(state_dir):
    """Uploads a recoloured copy of the picture the fixed scene's main flight draws, the way
    the illustration upload stores one (an override under the fleet root), and returns the
    override file's path."""
    vendored = illustrations.select_illustration(
        theme_preview.THEME_PREVIEW_ROUTE, None, state_dir=state_dir)
    override_dir = illustrations.override_dir_for_state_dir(state_dir)
    os.makedirs(override_dir, exist_ok=True)
    target = os.path.join(override_dir, os.path.basename(vendored))
    picture = Image.open(vendored).convert("RGBA")
    red, green, blue, alpha = picture.split()
    Image.merge("RGBA", (ImageChops.invert(red), green, blue, alpha)).save(target)
    return target


def test_replacing_the_artwork_regenerates_a_cached_frame_preview(tmp_path):
    """a preview cached with the old picture is not served once the picture is replaced: the
    next read renders again, shows the new artwork and leaves one file for the variant; an
    unchanged picture is still served from the cache, and the address the page puts in the
    image URL changes with the artwork"""
    state_dir = str(tmp_path)
    args = (state_dir, "grey", "departing", "small", "b")
    old = theme_preview.cached_frame_preview_bytes(*args)
    old_path = theme_preview.frame_cache_path(*args)
    old_version = theme_preview.frame_preview_version(
        "grey", "departing", "small", "b", state_dir=state_dir)
    assert theme_preview.cached_frame_preview_bytes(*args) == old
    directory = os.path.dirname(old_path)
    assert len(_pngs(directory)) == 1

    _replace_artwork(state_dir)

    new = theme_preview.cached_frame_preview_bytes(*args)
    assert new != old
    assert theme_preview.frame_cache_path(*args) != old_path
    assert theme_preview.frame_preview_version(
        "grey", "departing", "small", "b", state_dir=state_dir) != old_version
    assert _pngs(directory) == [os.path.basename(theme_preview.frame_cache_path(*args))]
    assert theme_preview.cached_frame_preview_bytes(*args) == new


def test_replacing_the_artwork_regenerates_a_cached_chip_preview(tmp_path):
    """the theme chip's cache follows the artwork the same way"""
    state_dir = str(tmp_path)
    old = theme_preview.cached_preview_bytes(state_dir, "grey", layout="b")
    old_path = theme_preview.cache_path(state_dir, "grey", layout="b")
    _replace_artwork(state_dir)
    new = theme_preview.cached_preview_bytes(state_dir, "grey", layout="b")
    assert new != old
    assert theme_preview.cache_path(state_dir, "grey", layout="b") != old_path


# --- names of registry profiles and the profiles a cache path accepts -------------

EE04 = hardware.REGISTRY[hardware.EVALUATION_KEY]
SIM_LANDSCAPE = hardware.REGISTRY[hardware.SIM_LANDSCAPE_KEY]
NAME_SEGMENT = re.compile(r"^[a-z0-9-]+$")


def test_registry_profiles_keep_their_cache_names():
    """the 13.3 inch type has no segment; the 7.3 inch type's name is its key
    and its own window, exactly as before"""
    assert theme_preview._profile_segment(hardware.REGISTRY[hardware.LEGACY_KEY]) is None
    assert theme_preview._profile_segment(EE04) == "seeed-ee04-7in3-spectra6-v48-30-702-448"
    assert theme_preview.frame_cache_path("/s", "white", "departing", "small", profile=EE04) == (
        "/s/frame_previews/white-departing-small-classic-"
        "seeed-ee04-7in3-spectra6-v48-30-702-448-3d65c7850977.png")
    assert theme_preview.cache_path("/s", "white", profile=EE04) == (
        "/s/theme_previews/white-sample-classic-"
        "seeed-ee04-7in3-spectra6-v48-30-702-448-851f42d21f88.png")
    assert theme_preview.frame_cache_path(
        "/s", "white", "departing", "small", profile=SIM_LANDSCAPE) == (
        "/s/frame_previews/white-departing-small-classic-sim-landscape-800x480-9da39eede438.png")


@pytest.mark.parametrize("change", [
    {"palette": (0, 0, 0, 255, 255, 255)},
    {"label": "another label"},
    {"width": 1024},
    {"inks": frozenset({0, 1})},
    {"layout_family": "other"},
    {"image_format": "other"},
    {"simulated": True},
])
def test_a_profile_that_differs_beyond_its_window_is_refused(tmp_path, change):
    foreign = dataclasses.replace(EE04, **change)
    assert foreign != EE04
    state_dir = str(tmp_path)
    assert theme_preview.frame_cache_path(
        state_dir, "white", "departing", "small", profile=foreign) is None
    assert theme_preview.cache_path(state_dir, "white", profile=foreign) is None
    assert theme_preview.frame_preview_version(
        "white", "departing", "small", profile=foreign, state_dir=state_dir) is None


def test_a_foreign_profile_with_a_window_is_refused_too(tmp_path):
    foreign = dataclasses.replace(
        EE04, width=1024, visible_window=hardware.VisibleWindow(x=1, y=2, width=3, height=4))
    assert theme_preview.frame_cache_path(
        str(tmp_path), "white", "departing", "small", profile=foreign) is None


def test_a_window_that_is_not_four_integers_is_refused(tmp_path):
    for window in (
            hardware.VisibleWindow(x="../..", y=0, width=10, height=10),
            hardware.VisibleWindow(x=1.5, y=0, width=10, height=10),
            hardware.VisibleWindow(x=-1, y=0, width=10, height=10),
            hardware.VisibleWindow(x=True, y=0, width=10, height=10)):
        crafted = dataclasses.replace(EE04, visible_window=window)
        assert theme_preview.frame_cache_path(
            str(tmp_path), "white", "departing", "small", profile=crafted) is None


def test_an_object_that_only_looks_like_a_registry_profile_is_refused(tmp_path):
    class Lookalike:
        key = hardware.EVALUATION_KEY
        width, height = EE04.width, EE04.height
        visible_window = EE04.visible_window

    assert theme_preview.cache_path(str(tmp_path), "white", profile=Lookalike()) is None
    assert theme_preview.frame_cache_path(
        str(tmp_path), "white", "departing", "small", profile=Lookalike()) is None


@pytest.mark.parametrize("margins", [
    (0, 0, 0, 0), (40, 20, 44, 6), (48, 30, 50, 2), (200, 120, 200, 120), (47, 31, 49, 3)])
@pytest.mark.parametrize("base", [EE04, SIM_LANDSCAPE])
def test_a_resolved_profile_is_named_by_its_registry_key_and_four_integers(
        tmp_path, base, margins):
    resolved = frame_window.resolve_profile(base, frame_window.Margins(*margins))
    window = resolved.visible_window
    assert window is not None
    path = theme_preview.frame_cache_path(
        str(tmp_path), "white", "departing", "small", profile=resolved)
    chip = theme_preview.cache_path(str(tmp_path), "white", profile=resolved)
    for found in (path, chip):
        assert found is not None
        name = os.path.basename(found)[:-len(".png")]
        assert NAME_SEGMENT.match(name), name
        assert "%s-v%d-%d-%d-%d-" % (base.key, window.x, window.y, window.width, window.height) in name
    assert theme_preview.frame_preview_version(
        "white", "departing", "small", profile=resolved, state_dir=str(tmp_path))


def test_each_window_of_a_frame_has_its_own_cache_name(tmp_path):
    names = {
        os.path.basename(theme_preview.frame_cache_path(
            str(tmp_path), "white", "departing", "small",
            profile=frame_window.resolve_profile(SIM_LANDSCAPE, frame_window.Margins(*m))))
        for m in ((0, 0, 0, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))}
    assert len(names) == 5
