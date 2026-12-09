# SPDX-License-Identifier: AGPL-3.0-only
"""The Console design system reference (the skill's `console.md`) stays equal to what it
describes: its token tables are the drift manifest's `console` section, the skill index lists it,
and the one route it names answers an administrator.

The reference and the skill index are Markdown read from the repository; the tables are parsed
cell by cell, never searched as text. Every comparison is a function of the document text, so a
negative test can hand it a damaged copy and see the damage reported by name.
"""
import os
import re

import pytest

import fleet_console_support as fx
from companion import prefs
from companion_markup import parse_html
from console_manifest import console_manifest
from skypane_test_support import REPO_ROOT

SKILL_DIR = os.path.join(REPO_ROOT, ".claude", "skills", "sketch-findings-skypane")
REFERENCES_DIR = os.path.join(SKILL_DIR, "references")
REFERENCE = os.path.join(REFERENCES_DIR, "console.md")
SKILL_INDEX = os.path.join(SKILL_DIR, "SKILL.md")
CONSOLE_ROUTE = "/components/console"

COLOURS_HEADER = ("Token", "Light", "Dark", "Used for")
LENGTHS_HEADER = ("Token", "Value", "Used for")
INDEX_HEADER = ("File", "Read when")

_CODE_SPAN = re.compile(r"`([^`]+)`")
_ONE_CODE_SPAN = re.compile(r"^`([^`]+)`$")
_SEPARATOR_CELL = re.compile(r"^:?-{3,}:?$")


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(lang="en")


@pytest.fixture
def served_page(app_server_in_process):
    """The Console components page as an administrator is served it, parsed."""
    fx.seed_fleet(app_server_in_process.state_dir)
    status, _headers, html = fx.get(
        app_server_in_process, fx.admin_cookie(app_server_in_process.state_dir), CONSOLE_ROUTE)
    assert status == 200
    return parse_html(html)


def _read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


@pytest.fixture(scope="module")
def reference_text():
    return _read(REFERENCE)


# --- Markdown tables, parsed cell by cell --------------------------------------------------


def _cells(line):
    """The trimmed cells of one table line (a code span never holds a pipe in this document)."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_separator(line):
    cells = _cells(line)
    return line.lstrip().startswith("|") and all(_SEPARATOR_CELL.match(c) for c in cells)


def _tables(text):
    """Every table of `text` as `(header cells, [row cells], h2, h3)`; the headings are the
    ones the table sits under."""
    lines = text.splitlines()
    found, h2, h3, index = [], "", "", 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("## "):
            h2, h3 = line[3:].strip(), ""
        elif line.startswith("### "):
            h3 = line[4:].strip()
        elif (line.lstrip().startswith("|") and index + 1 < len(lines)
              and _is_separator(lines[index + 1])):
            rows, index = [], index + 2
            while index < len(lines) and lines[index].lstrip().startswith("|"):
                rows.append(_cells(lines[index]))
                index += 1
            found.append((tuple(_cells(line)), rows, h2, h3))
            continue
        index += 1
    return found


def _table(text, header):
    """The rows of the one table whose header row is `header`, with its two headings; a
    missing, duplicated or empty table is an error, so a comparison cannot pass on nothing."""
    matches = [t for t in _tables(text) if t[0] == tuple(header)]
    assert len(matches) == 1, "expected one table headed %r, found %d" % (header, len(matches))
    _head, rows, h2, h3 = matches[0]
    assert rows, "the table headed %r has no data row" % (header,)
    return rows, h2, h3


def _one_span(cell):
    match = _ONE_CODE_SPAN.match(cell)
    return match.group(1) if match else None


# --- The token tables against the manifest -------------------------------------------------


def _colour_problems(text, section):
    """Differences between the colours table and `section["colors"]`, each naming a token."""
    rows, _h2, h3 = _table(text, COLOURS_HEADER)
    problems = [] if h3 == "Colours" else ["the colours table is not under Colours"]
    seen = {}
    for cells in rows:
        token = _one_span(cells[0])
        if token is None or len(cells) != len(COLOURS_HEADER):
            problems.append("malformed colours row %r" % (cells[0],))
            continue
        if token in seen:
            problems.append("%s appears twice" % token)
        seen[token] = (_one_span(cells[1]), _one_span(cells[2]))
    light, dark = section["colors"]["light"], section["colors"]["dark"]
    for token in sorted(set(light) - set(seen)):
        problems.append("%s is missing from the colours table" % token)
    for token in sorted(set(seen) - set(light)):
        problems.append("%s is in the colours table but not in the manifest" % token)
    for token in sorted(set(seen) & set(light)):
        if seen[token][0] != light[token]:
            problems.append("%s Light is %r, the manifest has %r" % (token, seen[token][0], light[token]))
        if seen[token][1] != dark[token]:
            problems.append("%s Dark is %r, the manifest has %r" % (token, seen[token][1], dark[token]))
    return problems


def _length_problems(text, section):
    """Differences between the lengths table and `section["lengths"]`, each naming a token."""
    rows, _h2, h3 = _table(text, LENGTHS_HEADER)
    problems = [] if h3 == "Lengths" else ["the lengths table is not under Lengths"]
    seen = {}
    for cells in rows:
        token = _one_span(cells[0])
        if token is None or len(cells) != len(LENGTHS_HEADER):
            problems.append("malformed lengths row %r" % (cells[0],))
            continue
        if token in seen:
            problems.append("%s appears twice" % token)
        seen[token] = _one_span(cells[1])
    listed = section["lengths"]
    for token in sorted(set(listed) - set(seen)):
        problems.append("%s is missing from the lengths table" % token)
    for token in sorted(set(seen) - set(listed)):
        problems.append("%s is in the lengths table but not in the manifest" % token)
    for token in sorted(set(seen) & set(listed)):
        if seen[token] != listed[token]:
            problems.append("%s is %r, the manifest has %r" % (token, seen[token], listed[token]))
    return problems


def _row_line(text, token):
    """The one line of `text` that opens a table row for `token`."""
    lines = [line for line in text.splitlines() if line.startswith("| `%s` " % token)]
    assert len(lines) == 1, "expected one row for %s, found %d" % (token, len(lines))
    return lines[0]


def test_the_colours_table_is_the_manifests_colours(reference_text):
    assert _colour_problems(reference_text, console_manifest()) == []


def test_the_lengths_table_is_the_manifests_lengths(reference_text):
    assert _length_problems(reference_text, console_manifest()) == []


def test_a_changed_colour_is_reported_by_token(reference_text):
    line = _row_line(reference_text, "--console-line")
    first_hex = re.search(r"`#[0-9A-F]{6}`", line).group(0)
    damaged = reference_text.replace(line, line.replace(first_hex, "`#E3E7EE`", 1))
    problems = _colour_problems(damaged, console_manifest())
    assert problems and all("--console-line " in p for p in problems), problems


def test_a_removed_colour_row_is_reported_by_token(reference_text):
    line = _row_line(reference_text, "--console-tint")
    damaged = reference_text.replace(line + "\n", "")
    assert _colour_problems(damaged, console_manifest()) == [
        "--console-tint is missing from the colours table"]


def test_an_extra_colour_row_is_reported_by_token(reference_text):
    line = _row_line(reference_text, "--console-tint")
    damaged = reference_text.replace(
        line, line + "\n| `--console-extra` | `#000000` | `#FFFFFF` | nothing |")
    assert _colour_problems(damaged, console_manifest()) == [
        "--console-extra is in the colours table but not in the manifest"]


def test_a_changed_length_is_reported_by_token(reference_text):
    line = _row_line(reference_text, "--console-sidebar-w")
    damaged = reference_text.replace(line, line.replace("`176px`", "`177px`"))
    problems = _length_problems(damaged, console_manifest())
    assert len(problems) == 1 and problems[0].startswith("--console-sidebar-w is '177px'")


def test_a_removed_or_extra_length_row_is_reported_by_token(reference_text):
    line = _row_line(reference_text, "--console-hit")
    removed = _length_problems(reference_text.replace(line + "\n", ""), console_manifest())
    assert removed == ["--console-hit is missing from the lengths table"]
    extra = _length_problems(
        reference_text.replace(line, line + "\n| `--console-extra` | `1px` | nothing |"),
        console_manifest())
    assert extra == ["--console-extra is in the lengths table but not in the manifest"]


def test_a_table_that_is_absent_cannot_pass(reference_text):
    renamed = reference_text.replace("| Token | Value | Used for |", "| Token | Size | Used for |")
    with pytest.raises(AssertionError, match="expected one table headed"):
        _length_problems(renamed, console_manifest())


# --- The skill index lists every reference ---------------------------------------------------


def _index_rows(skill_text):
    rows, _h2, _h3 = _table(skill_text, INDEX_HEADER)
    return [(_one_span(cells[0]), cells[1]) for cells in rows]


def test_the_skill_index_lists_the_console_reference():
    paths = [path for path, _when in _index_rows(_read(SKILL_INDEX))]
    assert "references/console.md" in paths


def test_every_row_of_the_skill_index_names_a_file_and_every_reference_has_a_row():
    paths = [path for path, _when in _index_rows(_read(SKILL_INDEX))]
    assert all(path and os.path.isfile(os.path.join(SKILL_DIR, path)) for path in paths), paths
    on_disk = {"references/" + name for name in os.listdir(REFERENCES_DIR) if name.endswith(".md")}
    assert on_disk <= set(paths), sorted(on_disk - set(paths))


# --- The one route the reference names -----------------------------------------------------


def _routes_named(text):
    """Every address the document names: a code span or a link target that starts with a slash."""
    spans = [span for span in _CODE_SPAN.findall(text) if span.startswith("/")]
    targets = [target for _label, target in re.findall(r"\[([^\]]*)\]\(([^)\s]+)\)", text)
              if target.startswith("/")]
    return sorted({value.split("#")[0] for value in spans + targets})


def test_the_route_the_reference_names_is_a_real_administrator_page(reference_text, served_page):
    assert _routes_named(reference_text) == [CONSOLE_ROUTE]
    assert served_page.select_one("main h1").text() == "Console components"
