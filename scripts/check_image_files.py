# SPDX-License-Identifier: AGPL-3.0-only
"""Image-file guard: no photograph and no unreviewed image enters the repository.

The repository is public, so a photo of a person or an artist's image must
never be committed by accident. Every tracked image file (by extension, any
letter case) must appear in a reviewed baseline with its SHA-256 and a
provenance note, and no tracked image may carry camera EXIF (Make, Model or
GPSInfo), even a baselined one. Images a test needs are generated in the
test, so they never need an entry.

Subcommands:
  check                          exit 1 with one line per finding
  list                           every tracked image and its baseline status
  add PATH... --provenance TEXT  record (or refresh) baseline entries

"Tracked" means `git ls-files`, which includes staged but uncommitted files.
Exit codes: 0 clean, 1 findings, 2 unreadable or malformed baseline.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_BASELINE = os.path.join(REPO_ROOT, "scripts", "data", "image_files.json")

IMAGE_SUFFIXES = (
    ".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif", ".avif",
    ".tif", ".tiff", ".bmp", ".mpo",
)

# EXIF tags that only a camera or phone writes: Make, Model, and the GPS IFD
# pointer. A rendered or generated image has none of them.
CAMERA_EXIF_TAGS = {0x010F: "Make", 0x0110: "Model", 0x8825: "GPSInfo"}

BASELINE_VERSION = 1


class BaselineError(Exception):
    """The baseline file is missing, unreadable or malformed."""


def is_image_path(path):
    return path.lower().endswith(IMAGE_SUFFIXES)


def tracked_images(repo):
    """Repo-relative paths of tracked image files, sorted."""
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=repo, capture_output=True, check=True
    )
    paths = result.stdout.decode("utf-8", "surrogateescape").split("\0")
    return sorted(p for p in paths if p and is_image_path(p))


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_baseline(path):
    """Return the baseline's `files` mapping, or raise BaselineError."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise BaselineError("%s: %s" % (path, exc)) from exc
    if not isinstance(data, dict):
        data = {}
    files = data.get("files")
    if data.get("version") != BASELINE_VERSION or not isinstance(files, dict):
        raise BaselineError("%s: expected version %d with a files object"
                            % (path, BASELINE_VERSION))
    for rel, entry in files.items():
        if not (isinstance(entry, dict) and isinstance(entry.get("sha256"), str)
                and str(entry.get("provenance", "")).strip()):
            raise BaselineError("%s: entry %s needs sha256 and provenance" % (path, rel))
    return files


def save_baseline(path, files):
    payload = {"version": BASELINE_VERSION,
               "files": {rel: files[rel] for rel in sorted(files)}}
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def camera_exif_tags(path):
    """Names of camera EXIF tags in the image; empty if none or unreadable.

    Formats Pillow cannot open (HEIC without a plugin, for example) skip this
    check, but they still need a baseline entry like any other image.
    """
    try:
        from PIL import Image
    except ImportError:
        return []
    try:
        with Image.open(path) as image:
            exif = image.getexif()
    except Exception:
        return []
    return [name for tag, name in CAMERA_EXIF_TAGS.items() if tag in exif]


def find_problems(repo, files):
    """Return (path, reason) findings for the tracked tree against the baseline."""
    problems = []
    tracked = tracked_images(repo)
    for rel in tracked:
        full = os.path.join(repo, rel)
        entry = files.get(rel)
        if entry is None:
            problems.append((rel, "not in baseline"))
        elif os.path.exists(full) and file_sha256(full) != entry["sha256"]:
            problems.append((rel, "content changed"))
        if os.path.exists(full):
            tags = camera_exif_tags(full)
            if tags:
                problems.append((rel, "camera EXIF (%s)" % ", ".join(tags)))
    tracked_set = set(tracked)
    for rel in sorted(files):
        if rel not in tracked_set:
            problems.append((rel, "stale entry"))
    return problems


def cmd_check(args):
    files = load_baseline(args.baseline)
    problems = find_problems(args.repo, files)
    for rel, reason in problems:
        print("%s: %s" % (reason, rel))
    return 1 if problems else 0


def cmd_list(args):
    files = load_baseline(args.baseline)
    for rel in tracked_images(args.repo):
        entry = files.get(rel)
        if entry is None:
            status = "not in baseline"
        elif file_sha256(os.path.join(args.repo, rel)) != entry["sha256"]:
            status = "content changed"
        else:
            status = "baselined"
        print("%-16s %s" % (status, rel))
    return 0


def cmd_add(args):
    provenance = args.provenance.strip()
    if not provenance:
        print("add: --provenance must not be empty", file=sys.stderr)
        return 2
    files = load_baseline(args.baseline)
    tracked = set(tracked_images(args.repo))
    for rel in args.paths:
        rel = os.path.relpath(os.path.join(args.repo, rel), args.repo)
        if rel not in tracked:
            print("add: %s is not a tracked image file" % rel, file=sys.stderr)
            return 2
        files[rel] = {"sha256": file_sha256(os.path.join(args.repo, rel)),
                      "provenance": provenance}
    save_baseline(args.baseline, files)
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = argparse.ArgumentParser(prog="check_image_files.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", default=REPO_ROOT, help="git work tree to scan")
    parser.add_argument("--baseline", default=DEFAULT_BASELINE, help="baseline JSON file")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="fail on unreviewed images and camera photographs")
    sub.add_parser("list", help="list tracked images with their baseline status")
    p_add = sub.add_parser("add", help="record baseline entries for tracked images")
    p_add.add_argument("paths", nargs="+")
    p_add.add_argument("--provenance", required=True)
    args = parser.parse_args(argv)
    handlers = {"check": cmd_check, "list": cmd_list, "add": cmd_add}
    try:
        return handlers[args.command](args)
    except BaselineError as exc:
        print("bad baseline: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
