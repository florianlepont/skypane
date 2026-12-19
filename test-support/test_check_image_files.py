# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for scripts/check_image_files.py, the image-file guard.

Loads the tool by file path (it is a standalone script, not a package) and
runs its CLI against throwaway git repositories built under `tmp_path`, with
an explicit `--repo` and `--baseline`, so the real repository is never read
or written. Every image is generated here with Pillow; none is committed.
"""
import importlib.util
import io
import json
import os
import subprocess

import pytest
from PIL import Image

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL_PATH = os.path.join(REPO_ROOT, "scripts", "check_image_files.py")

EXIF_MAKE = 0x010F
EXIF_MODEL = 0x0110
EXIF_GPS_IFD = 0x8825


def _load_tool():
    spec = importlib.util.spec_from_file_location("check_image_files", TOOL_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cif = _load_tool()


def _git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "test@example.invalid")
    _git(root, "config", "user.name", "Test")
    _git(root, "config", "commit.gpgsign", "false")
    return root


@pytest.fixture
def baseline(tmp_path):
    path = tmp_path / "baseline.json"
    path.write_text(json.dumps({"version": 1, "files": {}}))
    return path


def _png_bytes(colour=(10, 20, 30)):
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), colour).save(buf, format="PNG")
    return buf.getvalue()


def _jpeg_bytes(exif_tags=None):
    buf = io.BytesIO()
    image = Image.new("RGB", (8, 8), (200, 150, 100))
    if exif_tags:
        exif = Image.Exif()
        for tag, value in exif_tags.items():
            exif[tag] = value
        image.save(buf, format="JPEG", exif=exif)
    else:
        image.save(buf, format="JPEG")
    return buf.getvalue()


def _track(repo, rel, data, commit=True):
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    _git(repo, "add", rel)
    if commit:
        _git(repo, "commit", "-q", "-m", "add %s" % rel)


def _run(repo, baseline, *argv, capsys=None):
    code = cif.main(["--repo", str(repo), "--baseline", str(baseline), *argv])
    out = capsys.readouterr().out if capsys is not None else ""
    return code, out


def test_empty_repo_with_empty_baseline_passes(repo, baseline, capsys):
    _track(repo, "README.md", b"hello\n")
    code, _out = _run(repo, baseline, "check", capsys=capsys)
    assert code == 0


def test_unbaselined_image_fails(repo, baseline, capsys):
    _track(repo, "a.png", _png_bytes())
    code, out = _run(repo, baseline, "check", capsys=capsys)
    assert code == 1
    assert "a.png" in out
    assert "not in baseline" in out


def test_add_records_entry_and_check_passes(repo, baseline, capsys):
    _track(repo, "a.png", _png_bytes())
    code, _out = _run(repo, baseline, "add", "a.png", "--provenance", "synthetic",
                      capsys=capsys)
    assert code == 0
    data = json.loads(baseline.read_text())
    entry = data["files"]["a.png"]
    assert entry["provenance"] == "synthetic"
    assert len(entry["sha256"]) == 64
    code, _out = _run(repo, baseline, "check", capsys=capsys)
    assert code == 0


def test_add_requires_non_empty_provenance(repo, baseline, capsys):
    _track(repo, "a.png", _png_bytes())
    code, _out = _run(repo, baseline, "add", "a.png", "--provenance", "  ",
                      capsys=capsys)
    assert code != 0
    assert json.loads(baseline.read_text())["files"] == {}


def test_changed_content_fails(repo, baseline, capsys):
    _track(repo, "a.png", _png_bytes())
    _run(repo, baseline, "add", "a.png", "--provenance", "synthetic", capsys=capsys)
    _track(repo, "a.png", _png_bytes((99, 99, 99)))
    code, out = _run(repo, baseline, "check", capsys=capsys)
    assert code == 1
    assert "a.png" in out
    assert "content changed" in out


@pytest.mark.parametrize("rel", ["B.JPG", "dir/c.Heic", "d.mpo", "e.TIFF", "f.WebP"])
def test_extension_match_is_case_insensitive(repo, baseline, capsys, rel):
    _track(repo, rel, b"not really an image")
    code, out = _run(repo, baseline, "check", capsys=capsys)
    assert code == 1
    assert rel in out
    assert "not in baseline" in out


def test_non_image_file_is_ignored(repo, baseline, capsys):
    _track(repo, "notes.txt", b"text")
    _track(repo, "png.md", b"# not an image")
    code, out = _run(repo, baseline, "check", capsys=capsys)
    assert code == 0
    assert out.strip() == ""


@pytest.mark.parametrize("tags", [
    {EXIF_MAKE: "Canon"},
    {EXIF_MODEL: "Pixel 9"},
    {EXIF_GPS_IFD: {1: "N"}},
])
def test_camera_exif_fails_even_when_baselined(repo, baseline, capsys, tags):
    _track(repo, "photo.jpg", _jpeg_bytes(tags))
    _run(repo, baseline, "add", "photo.jpg", "--provenance", "synthetic", capsys=capsys)
    code, out = _run(repo, baseline, "check", capsys=capsys)
    assert code == 1
    assert "photo.jpg" in out
    assert "camera EXIF" in out


def test_synthetic_jpeg_without_camera_tags_passes(repo, baseline, capsys):
    _track(repo, "card.jpg", _jpeg_bytes({0x0131: "skypane test"}))
    _run(repo, baseline, "add", "card.jpg", "--provenance", "synthetic", capsys=capsys)
    code, _out = _run(repo, baseline, "check", capsys=capsys)
    assert code == 0


def test_untracked_image_is_ignored(repo, baseline, capsys):
    _track(repo, "README.md", b"hello\n")
    (repo / "loose.png").write_bytes(_png_bytes())
    code, _out = _run(repo, baseline, "check", capsys=capsys)
    assert code == 0


def test_staged_uncommitted_image_is_checked(repo, baseline, capsys):
    _track(repo, "README.md", b"hello\n")
    _track(repo, "staged.png", _png_bytes(), commit=False)
    code, out = _run(repo, baseline, "check", capsys=capsys)
    assert code == 1
    assert "staged.png" in out


def test_list_prints_every_image_with_status(repo, baseline, capsys):
    _track(repo, "a.png", _png_bytes())
    _track(repo, "b.png", _png_bytes((1, 2, 3)))
    _run(repo, baseline, "add", "a.png", "--provenance", "synthetic", capsys=capsys)
    code, out = _run(repo, baseline, "list", capsys=capsys)
    assert code == 0
    lines = {line.split()[-1]: line for line in out.splitlines() if line.strip()}
    assert "baselined" in lines["a.png"]
    assert "not in baseline" in lines["b.png"]


def test_stale_entry_fails(repo, baseline, capsys):
    _track(repo, "a.png", _png_bytes())
    _run(repo, baseline, "add", "a.png", "--provenance", "synthetic", capsys=capsys)
    _git(repo, "rm", "-q", "a.png")
    _git(repo, "commit", "-q", "-m", "remove")
    code, out = _run(repo, baseline, "check", capsys=capsys)
    assert code == 1
    assert "a.png" in out
    assert "stale entry" in out


def test_bad_baseline_file_exits_2(repo, tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    _track(repo, "README.md", b"hello\n")
    code, _out = _run(repo, bad, "check", capsys=capsys)
    assert code == 2


def test_baseline_is_written_with_sorted_keys(repo, baseline, capsys):
    _track(repo, "z.png", _png_bytes())
    _track(repo, "a.png", _png_bytes((5, 5, 5)))
    _run(repo, baseline, "add", "z.png", "a.png", "--provenance", "synthetic",
         capsys=capsys)
    data = json.loads(baseline.read_text())
    assert list(data["files"]) == ["a.png", "z.png"]
    assert data["version"] == 1
