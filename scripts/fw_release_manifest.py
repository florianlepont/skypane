# SPDX-License-Identifier: AGPL-3.0-only
"""scripts/fw_release_manifest.py -- generates the release manifest
`server.firmware.registry.publish_release` expects (version,
hardware_type, build, sha256, size, released_at, commit, notes), plus an
optional Markdown release body for the GitHub Release text. Every field
comes from git and the image file itself: there is no hand-written text
anywhere in the output. Stdlib only, argument lists to subprocess only
-- never a raw shell string.

The image is parsed and checked against the declared hardware type with
the same server.firmware.image validator the registry uses, so a
wrong-type, mis-versioned or unsigned image fails here, before anything
is published. Run it from the repository root with PYTHONPATH=. so the
`server` package is importable; it needs no third-party package.
The signing policy (signature required, key modulus compared) comes from
the hardware type's profile, the same source the registry's publish gate
uses. `--check-only` runs that validation alone and writes nothing.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

from server import hardware
from server.firmware import image as firmware_image
from server.firmware import registry as firmware_registry

# A CI-tagged release, e.g. "fw-v1.3.0" -- the same shape
# server.firmware.registry.RELEASE_TAG_RE requires.
RELEASE_TAG_RE = re.compile(
    r"\Afw-v(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\Z"
)

# Matches server.firmware.registry's own release-note limits: at most
# 60 notes, each truncated to 200 characters.
MAX_NOTES = 60
NOTE_MAX_LEN = 200

_GIT_TIMEOUT_S = 30

# A conventional-commit prefix: "fix(firmware): ", "feat!: ", "docs: ".
_CONVENTIONAL_PREFIX_RE = re.compile(r"\A([A-Za-z]+)(?:\([^()]*\))?!?:\s*")
# Types that describe repository upkeep rather than a change the frame's
# owner could notice; a subject carrying one never becomes a note.
_HOUSEKEEPING_TYPES = frozenset({"chore", "ci", "build", "test", "tests", "style", "docs"})
# A planning-phase prefix: the word "Phase", a number, then a colon or dash.
_PHASE_PREFIX_RE = re.compile(r"\Aphase\s+\d+(?:\.\d+)*\s*[:–—-]\s*", re.IGNORECASE)
# One or more trailing pull-request references: " (#161)", " (#12) (#13)".
_TRAILING_PR_REF_RE = re.compile(r"(?:\s*\(#\d+\))+\s*\Z")
# Subjects that carry no information for the reader.
_NOISE_SUBJECT_RE = re.compile(r"\A(?:merge\b|wip\b|fixup!|squash!)", re.IGNORECASE)


def _version_tuple(tag):
    """(major, minor, patch) for a valid release tag, else None."""
    match = RELEASE_TAG_RE.match(tag)
    if not match:
        return None
    return tuple(int(group) for group in match.groups())


def _git(repo, args):
    """Run `git -C repo <args>` and return stdout. Raises RuntimeError
    (never a bare CalledProcessError) so callers can report one clean
    message instead of a traceback.
    """
    result = subprocess.run(
        ["git", "-C", repo] + args,
        capture_output=True, text=True, timeout=_GIT_TIMEOUT_S,
    )
    if result.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (args, result.stderr.strip()))
    return result.stdout


def previous_tag(repo, tag):
    """The highest fw-v* tag, by version order, among the tags
    reachable from `tag` and strictly below it -- never the most
    recently *created* tag, since a bench or backport tag can exist out
    of version order. None if `tag` is the first release.
    """
    target = _version_tuple(tag)
    if target is None:
        raise ValueError("tag: %r does not match fw-vX.Y.Z" % tag)
    raw = _git(repo, ["tag", "--list", "fw-v*", "--merged", tag])
    best_tag = None
    best_version = None
    for candidate in raw.splitlines():
        candidate = candidate.strip()
        if not candidate or candidate == tag:
            continue
        version = _version_tuple(candidate)
        if version is None or version >= target:
            continue
        if best_version is None or version > best_version:
            best_version = version
            best_tag = candidate
    return best_tag


def clean_note(subject):
    """One commit subject as a plain, sentence-case release note, or None
    when the subject is not worth showing.

    Pure and deterministic: strips trailing "(#123)" pull-request
    references, a conventional-commit "type(scope): " prefix and a
    "Phase NN: " planning prefix, then upper-cases the first letter. A
    subject that is empty after stripping, a merge/WIP/fixup line, or a
    housekeeping type (chore, ci, build, test, style, docs) yields None.
    """
    text = _TRAILING_PR_REF_RE.sub("", subject.strip()).strip()
    prefix = _CONVENTIONAL_PREFIX_RE.match(text)
    if prefix is not None:
        if prefix.group(1).lower() in _HOUSEKEEPING_TYPES:
            return None
        text = text[prefix.end():]
    text = _PHASE_PREFIX_RE.sub("", text.strip()).strip()
    if not text or _NOISE_SUBJECT_RE.match(text):
        return None
    return text[0].upper() + text[1:]


def clean_notes(subjects):
    """`clean_note()` over `subjects`, order kept, empties dropped and
    repeats removed (two commits can reduce to the same sentence), each
    truncated to NOTE_MAX_LEN characters.
    """
    notes = []
    for subject in subjects:
        note = clean_note(subject)
        if note is None:
            continue
        note = note[:NOTE_MAX_LEN]
        if note not in notes:
            notes.append(note)
    return notes


def commit_notes(repo, prev_tag, tag):
    """Newest-first `firmware/` commit subjects strictly after
    `prev_tag` up to and including `tag` (all of them, for the first
    release), no merges, each cleaned by `clean_notes()` (so each is at
    most NOTE_MAX_LEN characters). Capped at MAX_NOTES entries; when
    more exist, the last kept entry is replaced by "and N earlier
    commits" naming the true remaining count.

    The notes are display text only: the frame verifies the signed image
    and its sha256, never this list.
    """
    range_arg = "%s..%s" % (prev_tag, tag) if prev_tag else tag
    raw = _git(repo, ["log", "--no-merges", "--format=%s", range_arg, "--", "firmware/"])
    subjects = clean_notes(raw.splitlines())
    if len(subjects) <= MAX_NOTES:
        return subjects
    kept = subjects[: MAX_NOTES - 1]
    remaining = len(subjects) - len(kept)
    kept.append("and %d earlier commits" % remaining)
    return kept


def _commit_and_date(repo, tag):
    commit = _git(repo, ["rev-list", "-n", "1", tag]).strip()
    released_at = _git(repo, ["show", "-s", "--format=%cI", commit]).strip()
    return commit, released_at


def _hash_and_size(image_path):
    """SHA-256 hex digest and byte size of the image file, read in
    64 KiB chunks so this never depends on how large the image is.
    """
    digest = hashlib.sha256()
    size = 0
    with open(image_path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _release_environ():
    """Environment mapping used to resolve hardware profiles. A copy of the
    process environment with the second-hardware switch forced on and the
    simulation switch off: release tooling accepts every registered real
    type whatever the host exports, and never a simulated one. The process
    environment itself is not modified.
    """
    env = dict(os.environ)
    env[hardware.SECOND_ENV_VAR] = "1"
    env.pop(hardware.SIM_ENV_VAR, None)
    return env


def _profile(hardware_type):
    return hardware.get_profile(hardware_type, _release_environ())


def size_bound(hardware_type):
    """Largest image, in bytes, the declared type's OTA slot holds. The
    hardware profile is the only place this number lives.
    """
    return _profile(hardware_type).firmware.max_app_bytes


def check_image(image_path, hardware_type, version=None):
    """Parse the image at `image_path` and validate it for
    `hardware_type` (chip id, project name, descriptor version equal to
    `version` when given, signature sector, size bound). Returns the
    parsed image; raises ValueError naming the offending field.
    """
    profile = _profile(hardware_type)
    with open(image_path, "rb") as fh:
        data = fh.read()
    require_signature, expected_modulus = firmware_image.signing_policy(profile.firmware)
    return firmware_image.validate_for_target(
        data,
        profile.firmware,
        manifest_version=version,
        require_signature=require_signature,
        expected_modulus=expected_modulus,
    )


def build_manifest(repo, tag, image_path, hardware_type=hardware.LEGACY_KEY):
    """The release manifest dict for `tag`'s image at `image_path`.
    Raises ValueError for a malformed tag or an image that does not
    validate for `hardware_type`, and RuntimeError for a git failure
    (for example an unknown tag) -- both are caller errors the release
    job must fail on before anything is published, never silently
    coerced. The build number comes from the descriptor version.
    """
    if _version_tuple(tag) is None:
        raise ValueError("tag: %r does not match fw-vX.Y.Z" % tag)

    image = check_image(image_path, hardware_type, tag)
    sha256, size = _hash_and_size(image_path)

    prev_tag = previous_tag(repo, tag)
    notes = commit_notes(repo, prev_tag, tag)
    commit, released_at = _commit_and_date(repo, tag)

    return {
        "version": tag,
        "hardware_type": hardware_type,
        "build": firmware_registry.build_number(image.version),
        "sha256": sha256,
        "size": size,
        "released_at": released_at,
        "commit": commit,
        "notes": notes,
    }


def render_notes_md(tag, notes):
    """A Markdown release body: a heading naming the tag, then a bullet
    per note -- the exact text `gh release create --notes-file` posts.
    """
    lines = ["## %s" % tag, ""]
    if notes:
        lines += ["- %s" % note for note in notes]
    else:
        lines.append("- No firmware/ changes recorded for this release.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = argparse.ArgumentParser(prog="fw_release_manifest.py")
    parser.add_argument("--tag", required=True, help="release tag, e.g. fw-v1.3.0")
    parser.add_argument("--image", required=True, help="path to the signed image")
    parser.add_argument("--out", help="path to write the manifest JSON")
    parser.add_argument(
        "--hardware-type", default=hardware.LEGACY_KEY,
        help="hardware type key the image is built for (default: %(default)s)",
    )
    parser.add_argument(
        "--check-only", action="store_true",
        help="validate the image for the hardware type and write nothing",
    )
    parser.add_argument("--repo", default=".", help="git repository root (default: cwd)")
    parser.add_argument("--notes-md", help="also write a Markdown release body here")
    args = parser.parse_args(argv)
    if not args.check_only and not args.out:
        parser.error("--out is required unless --check-only is given")

    try:
        if args.check_only:
            if _version_tuple(args.tag) is None:
                raise ValueError("tag: %r does not match fw-vX.Y.Z" % args.tag)
            check_image(args.image, args.hardware_type, args.tag)
            return 0
        manifest = build_manifest(args.repo, args.tag, args.image, args.hardware_type)
    except (ValueError, RuntimeError, OSError) as exc:
        print("fw_release_manifest.py: %s" % exc, file=sys.stderr)
        return 2

    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(manifest, indent=1, sort_keys=True))
        fh.write("\n")

    if args.notes_md:
        with open(args.notes_md, "w", encoding="utf-8") as fh:
            fh.write(render_notes_md(args.tag, manifest["notes"]))

    return 0


if __name__ == "__main__":
    sys.exit(main())
