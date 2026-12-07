#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Compression ratio of every shipped production screen. Run with the server
venv (it renders with Pillow):

    server/.venv/bin/python3 scripts/measure_panel_compression.py [--cases A,B] [--out FILE]
    server/.venv/bin/python3 scripts/measure_panel_compression.py --list

The cases are the golden cases of server/test_golden_render.py (classic
screens, 1200x1600) and server/test_golden_giant_render.py (giant screens in
both panel sizes, and the giant status screens), imported, never copied. Each
case is packed with server/panel_format.pack_panel (two pixels per byte) and
raw-deflated with zlib at levels 1, 6 and 9 using the exact parameters the
server encoder uses (wbits -15, memLevel 8, default strategy). The report is
deterministic text: the same cases on the same Python, Pillow and zlib give
the same bytes.

`--list` prints the case names and raw sizes without rendering anything.
Exit 2 when the installed Pillow differs from the one the golden manifests
record, because the rendered pixels would then not be the shipped ones.

Each case is also compared byte for byte with the golden manifest of its suite
and the report says which cases reproduce it. A machine whose text layout
differs from the build image (Pillow without libraqm, for example) renders
different pixels; `--require-golden` exits 2 on any such case, and a report
with mismatching cases must be regenerated in the build image before any ratio
from it is quoted.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import statistics
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
SERVER_DIR = os.path.join(REPO_ROOT, "server")
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import PIL  # noqa: E402
from PIL import Image  # noqa: E402

from server import panel_format  # noqa: E402

LEVELS = (1, 6, 9)
WBITS = -15  # raw deflate: no zlib header or checksum, as the device inflates it
MEM_LEVEL = 8
# canvas bytes (one byte per pixel) -> (width, height), the two panel sizes
CANVAS_SIZES = {1200 * 1600: (1200, 1600), 800 * 480: (800, 480)}
PACKED_SIZES = {(1200, 1600): 960000, (800, 480): 192000}
MANIFESTS = {"classic": "legacy_render_baseline.json", "giant": "giant_render_baseline.json"}


def _load_module(name):
    spec = importlib.util.spec_from_file_location(
        "measure_" + name, os.path.join(SERVER_DIR, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _group(source, name):
    if source == "classic":
        return "classic"
    if name.startswith("status_") or name.startswith("giant_flat_"):
        return "status"
    return "giant"


def _expected_size(source, name):
    """Panel size from the case name: only the giant landscape cases and status
    screens are 800x480; render_panel and the portrait giant cases are 1200x1600."""
    if source == "giant" and "landscape" in name:
        return (800, 480)
    return (1200, 1600)


def enumerate_cases():
    """[(name, group, (width, height), produce)] for every golden case, without
    rendering. `produce` returns the case's bytes: a packed panel (classic) or
    the canvas bytes (giant). The golden manifest of the suite a case comes from
    is found by `_source_of(group)`."""
    classic = _load_module("test_golden_render")
    giant = _load_module("test_golden_giant_render")
    cases = []
    for source, module in (("classic", classic), ("giant", giant)):
        for name, produce in module.golden_cases():
            size = _expected_size(source, name)
            cases.append((name, _group(source, name), size, produce))
    return cases


def _source_of(group):
    return "classic" if group == "classic" else "giant"


def load_manifests():
    """{"classic": manifest, "giant": manifest}: the golden manifests, parsed."""
    out = {}
    for source, name in MANIFESTS.items():
        with open(os.path.join(SERVER_DIR, "fixtures", "golden", name),
                  encoding="utf-8") as fh:
            out[source] = json.load(fh)
    return out


def check_pillow():
    """Error text when the installed Pillow is not the golden manifests' one."""
    recorded = {m["pillow_version"] for m in load_manifests().values()}
    if recorded != {PIL.__version__}:
        return ("installed Pillow %s differs from the golden manifests' %s; the rendered "
                "pixels would not be the shipped ones" % (PIL.__version__, ",".join(sorted(recorded))))
    return None


def packed_panel(produce, size):
    """(packed panel, sha256 of the case's own bytes): the panel is two pixels
    per byte, the hash is what the golden manifest records for the case."""
    data = produce()
    digest = hashlib.sha256(data).hexdigest()
    if len(data) == PACKED_SIZES[size]:
        return data, digest  # render_panel already packs
    if CANVAS_SIZES.get(len(data)) != size:
        raise ValueError("case produced %d bytes, expected a %dx%d panel or canvas"
                         % (len(data), size[0], size[1]))
    return panel_format.pack_panel(Image.frombytes("P", size, data)), digest


def deflate(data, level):
    """Raw deflate with the server encoder's parameters."""
    comp = zlib.compressobj(level, zlib.DEFLATED, WBITS, MEM_LEVEL, zlib.Z_DEFAULT_STRATEGY)
    return comp.compress(data) + comp.flush()


def measure(cases):
    """One result per case: name, group, size, raw bytes, compressed bytes per
    level, and `golden` (the case's bytes equal the golden manifest's)."""
    manifests = load_manifests()
    results = []
    for name, group, size, produce in cases:
        packed, digest = packed_panel(produce, size)
        recorded = manifests[_source_of(group)]["cases"].get(name, {}).get("sha256")
        if len(packed) != PACKED_SIZES[size]:
            raise ValueError("%s packed to %d bytes, expected %d"
                             % (name, len(packed), PACKED_SIZES[size]))
        results.append({"name": name, "group": group, "size": size, "raw": len(packed),
                        "golden": digest == recorded,
                        "level": {lv: len(deflate(packed, lv)) for lv in LEVELS}})
    return results


def _fmt_num(value):
    return "%d" % value if float(value).is_integer() else "%.1f" % value


def _group_lines(results):
    lines = []
    groups = {}
    for r in results:
        groups.setdefault((r["group"], r["size"]), []).append(r)
    for (group, size), items in sorted(groups.items(), key=lambda kv: (kv[0][0], -kv[0][1][0])):
        lines.append("group %s %dx%d: n %d, raw %d bytes"
                     % (group, size[0], size[1], len(items), items[0]["raw"]))
        for lv in LEVELS:
            ratios = [r["level"][lv] / r["raw"] for r in items]
            lines.append("  level %d ratio min %.3f median %.3f max %.3f"
                         % (lv, min(ratios), statistics.median(ratios), max(ratios)))
        sizes = [r["level"][9] for r in items]
        worst = max(items, key=lambda r: r["level"][9])
        lines.append("  level 9 bytes min %s median %s max %s (largest: %s)"
                     % (_fmt_num(min(sizes)), _fmt_num(statistics.median(sizes)),
                        _fmt_num(max(sizes)), worst["name"]))
    return lines


def report_text(results):
    """The deterministic report: header, one line per case, one block per group."""
    lines = ["panel compression: packed panel, raw deflate",
             "python %s, Pillow %s, zlib %s" % (
                 sys.version.split()[0], PIL.__version__, zlib.ZLIB_RUNTIME_VERSION),
             "parameters: zlib wbits %d, memLevel %d, default strategy, levels %s"
             % (WBITS, MEM_LEVEL, " ".join(str(lv) for lv in LEVELS)),
             "cases: %d" % len(results)]
    matching = sum(1 for r in results if r["golden"])
    lines.append("golden manifest bytes reproduced: %d of %d cases" % (matching, len(results)))
    if matching != len(results):
        lines.append("WARNING: %d cases render differently from the golden manifest on this "
                     "machine (text layout); regenerate in the build image before quoting a "
                     "ratio from them" % (len(results) - matching))
    lines += ["", "case group size raw level1 level6 level9 ratio9 golden"]
    for r in results:
        lines.append("%s %s %dx%d %d %d %d %d %.3f %s" % (
            r["name"], r["group"], r["size"][0], r["size"][1], r["raw"],
            r["level"][1], r["level"][6], r["level"][9], r["level"][9] / r["raw"],
            "yes" if r["golden"] else "no"))
    lines.append("")
    lines.extend(_group_lines(results))
    return "\n".join(lines) + "\n"


def list_text(cases):
    return "".join("%s %s %dx%d %d\n" % (name, group, size[0], size[1], PACKED_SIZES[size])
                   for name, group, size, _ in cases)


def select_cases(cases, wanted):
    """The cases named in the comma-separated `wanted` (None keeps all); ValueError
    on an unknown name."""
    if wanted is None:
        return cases
    names = [n for n in wanted.split(",") if n]
    known = {c[0] for c in cases}
    unknown = [n for n in names if n not in known]
    if unknown:
        raise ValueError("unknown case name(s): %s" % ", ".join(unknown))
    return [c for c in cases if c[0] in set(names)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cases", help="comma-separated case names (default: all)")
    parser.add_argument("--out", help="also write the report to this file")
    parser.add_argument("--list", action="store_true",
                        help="print case names and raw sizes without rendering")
    parser.add_argument("--require-golden", action="store_true",
                        help="exit 2 when any case differs from its golden manifest bytes")
    args = parser.parse_args(argv)
    cases = enumerate_cases()
    try:
        cases = select_cases(cases, args.cases)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.list:
        sys.stdout.write(list_text(cases))
        return 0
    problem = check_pillow()
    if problem:
        print(problem, file=sys.stderr)
        return 2
    results = measure(cases)
    text = report_text(results)
    sys.stdout.write(text)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
    if args.require_golden and not all(r["golden"] for r in results):
        print("some cases differ from the golden manifest bytes", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
