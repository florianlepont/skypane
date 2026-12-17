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
from skypane_contrast_check import WCAG_AA_UI_COMPONENT, contrast_ratio
from skypane_test_support import REPO_ROOT

SKILL_DIR = os.path.join(REPO_ROOT, ".claude", "skills", "sketch-findings-skypane")
REFERENCES_DIR = os.path.join(SKILL_DIR, "references")
REFERENCE = os.path.join(REFERENCES_DIR, "console.md")
SKILL_INDEX = os.path.join(SKILL_DIR, "SKILL.md")
CONSOLE_ROUTE = "/components/console"

COLOURS_HEADER = ("Token", "Light", "Dark", "Used for")
LENGTHS_HEADER = ("Token", "Value", "Used for")
INDEX_HEADER = ("File", "Read when")
COMPONENTS_HEADER = ("Component", "Class", "Drawn size", "Sample")
CONTRAST_HEADER = ("Edge against", "Light", "Dark")
SECTIONS = (
    "Scope and breakpoints", "Phone", "Rules that never bend", "Which component for which job", "Tokens",
    "Type scale", "Components", "Touch", "Contrast and focus", "Where it is checked")
SECTIONS_WITH_SUBHEADINGS = ("Tokens", "Components", "Touch")
CONTRAST_ROWS = {
    "the page": "--console-page", "the sidebar": "--console-sidebar", "the tint": "--console-tint"}
EDGE_TOKEN = "--console-line-strong"
PATH_SUFFIXES = (".py", ".css", ".js", ".json", ".md")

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
    damaged = reference_text.replace(line, line.replace("`196px`", "`189px`"))
    problems = _length_problems(damaged, console_manifest())
    assert len(problems) == 1 and problems[0].startswith("--console-sidebar-w is '189px'")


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


# --- Headings and links ----------------------------------------------------------------------


def _headings(text):
    """Every heading of `text` as `(level, title)`."""
    found = []
    for line in text.splitlines():
        match = re.match(r"^(#{1,6}) +(.+?) *$", line)
        if match:
            found.append((len(match.group(1)), match.group(2)))
    return found


def _slug(title):
    """The GitHub-style anchor of a heading: lower case, punctuation other than hyphens
    removed, spaces turned into hyphens."""
    return re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")


def _links(text):
    """`(label, target)` of every Markdown link outside a code span."""
    return re.findall(r"\[([^\]]*)\]\(([^)\s]+)\)", _CODE_SPAN.sub("", text))


def _link_problems(text, base_dir, only=lambda target: True):
    """Links of `text` (a document in `base_dir`) that do not resolve: a file that is not there,
    a fragment that is no heading of its target, a route other than the Console page."""
    problems = []
    for _label, target in _links(text):
        if not only(target) or "://" in target:
            continue
        if target.startswith("/"):
            if target.split("#")[0] != CONSOLE_ROUTE:
                problems.append("unknown route %s" % target)
            continue
        name, _hash, fragment = target.partition("#")
        path = os.path.normpath(os.path.join(base_dir, name)) if name else None
        if name and not os.path.isfile(path):
            problems.append("broken link %s" % target)
            continue
        if fragment:
            body = _read(path) if path else text
            slugs = [_slug(title) for _level, title in _headings(body)]
            if fragment not in slugs:
                problems.append("broken fragment %s" % target)
    return problems


def test_the_sections_are_the_agreed_ones_in_order(reference_text):
    headings = _headings(reference_text)
    assert [title for level, title in headings if level == 1] == ["The Console design system"]
    assert tuple(title for level, title in headings if level == 2) == SECTIONS


def test_every_heading_slug_is_unique_and_sub_headings_sit_in_three_sections(reference_text):
    headings = _headings(reference_text)
    slugs = [_slug(title) for _level, title in headings]
    assert len(slugs) == len(set(slugs)), sorted({s for s in slugs if slugs.count(s) > 1})
    parent = ""
    for level, title in headings:
        if level == 2:
            parent = title
        if level == 3:
            assert parent in SECTIONS_WITH_SUBHEADINGS, (title, parent)


def test_every_link_of_the_reference_resolves(reference_text):
    assert _link_problems(reference_text, REFERENCES_DIR) == []


def test_every_link_to_the_reference_from_the_skill_resolves():
    names = ["SKILL.md"] + ["references/" + n for n in sorted(os.listdir(REFERENCES_DIR))
                            if n.endswith(".md")]
    for name in names:
        path = os.path.join(SKILL_DIR, name)
        problems = _link_problems(_read(path), os.path.dirname(path),
                                  only=lambda target: "console.md" in target)
        assert problems == [], (name, problems)


def test_a_broken_file_link_and_a_broken_fragment_are_reported(reference_text):
    file_problems = _link_problems(
        reference_text + "\n[x](no-such-reference.md)\n", REFERENCES_DIR)
    assert file_problems == ["broken link no-such-reference.md"]
    fragment_problems = _link_problems(
        reference_text + "\n[x](tokens-and-theming.md#no-such-heading)\n", REFERENCES_DIR)
    assert fragment_problems == ["broken fragment tokens-and-theming.md#no-such-heading"]
    own = _link_problems(reference_text + "\n[x](#no-such-heading)\n", REFERENCES_DIR)
    assert own == ["broken fragment #no-such-heading"]


# --- Paths ---------------------------------------------------------------------------------


def _path_problems(text):
    """Code spans that name a repository file which is not there. A span with a slash is a path
    from the repository root; a bare name must be a sibling reference."""
    problems = []
    for span in _CODE_SPAN.findall(text):
        if not span.endswith(PATH_SUFFIXES) or "*" in span or "<" in span or " " in span:
            continue
        base = REPO_ROOT if "/" in span else REFERENCES_DIR
        if not os.path.isfile(os.path.join(base, span)):
            problems.append("missing path %s" % span)
    return problems


def test_every_file_the_reference_names_exists(reference_text):
    assert _path_problems(reference_text) == []


def test_a_missing_path_and_a_bare_file_name_are_reported(reference_text):
    damaged = reference_text + "\n`companion/no_such_file.py` and `style-console.css`\n"
    assert _path_problems(damaged) == [
        "missing path companion/no_such_file.py", "missing path style-console.css"]


# --- The components table against the served page -------------------------------------------


def _sample_problems(text, root):
    """Problems of the Components table: a class that is not drawn on the page, a Sample link
    that is not an id of the page, a family of the page that has no Sample link."""
    rows, _h2, _h3 = _table(text, COMPONENTS_HEADER)
    problems, linked = [], set()
    for cells in rows:
        name, classes, sample = cells[0], cells[1], cells[3]
        if classes != "none":
            selectors = _CODE_SPAN.findall(classes)
            if not selectors:
                problems.append("%s: no selector in the Class cell" % name)
            for selector in selectors:
                if not _selector_matches(root, selector):
                    problems.append("%s: unknown class %s" % (name, selector))
        if sample == "none":
            continue
        link = re.match(r"^\[[^\]]+\]\(%s#([\w-]+)\)$" % re.escape(CONSOLE_ROUTE), sample)
        if not link:
            problems.append("%s: the Sample cell is not a link to the page" % name)
        elif not root.select("#" + link.group(1)):
            problems.append("%s: unknown sample id %s" % (name, link.group(1)))
        else:
            linked.add(link.group(1))
    for family in root.select("section.console-family"):
        if family.attrs["id"] not in linked:
            problems.append("family %s has no entry" % family.attrs["id"])
    return problems


def _selector_matches(root, selector):
    try:
        return bool(root.select(selector))
    except ValueError:
        return False


def test_the_components_table_matches_the_served_page(reference_text, served_page):
    rows, _h2, _h3 = _table(reference_text, COMPONENTS_HEADER)
    assert len(rows) >= 8
    assert _sample_problems(reference_text, served_page) == []


def test_the_page_has_the_fifteen_families_the_table_must_cover(served_page):
    ids = [family.attrs["id"] for family in served_page.select("section.console-family")]
    assert len(ids) == 15 and len(set(ids)) == 15


def test_an_unknown_class_and_an_unknown_sample_id_are_reported(reference_text, served_page):
    unknown_class = reference_text.replace("`.console-back`", "`.console-nope`", 1)
    assert _sample_problems(unknown_class, served_page) == [
        "Back link: unknown class .console-nope"]
    unknown_id = reference_text.replace("#components-console-toast", "#components-console-nope", 1)
    problems = _sample_problems(unknown_id, served_page)
    assert "Toast: unknown sample id components-console-nope" in problems


def test_a_family_without_an_entry_is_reported(reference_text, served_page):
    row = [line for line in reference_text.splitlines()
           if "#components-console-toast" in line and line.startswith("| ")]
    assert len(row) == 1
    damaged = reference_text.replace(row[0] + "\n", "")
    assert _sample_problems(damaged, served_page) == [
        "family components-console-toast has no entry"]


# --- Contrast ------------------------------------------------------------------------------


def _contrast_problems(text, section):
    """Differences between the contrast table and the ratios of the manifest's edge colour
    against the page, the sidebar and the tint."""
    rows, _h2, _h3 = _table(text, CONTRAST_HEADER)
    problems, seen = [], set()
    for cells in rows:
        label = cells[0]
        token = CONTRAST_ROWS.get(label)
        if token is None:
            problems.append("%s: unknown row" % label)
            continue
        seen.add(label)
        for theme, cell in (("light", cells[1]), ("dark", cells[2])):
            ratio = contrast_ratio(
                section["colors"][theme][EDGE_TOKEN], section["colors"][theme][token])
            if cell != "%.2f" % ratio:
                problems.append("%s %s is %r, the manifest gives %.2f" % (label, theme, cell, ratio))
            if ratio < WCAG_AA_UI_COMPONENT:
                problems.append("%s %s is below 3:1" % (label, theme))
    problems += ["%s: missing row" % label for label in CONTRAST_ROWS if label not in seen]
    return problems


def test_the_contrast_table_is_what_the_manifest_gives(reference_text):
    assert _contrast_problems(reference_text, console_manifest()) == []


def test_a_changed_contrast_value_is_reported_by_row(reference_text):
    line = [ln for ln in reference_text.splitlines() if ln.startswith("| the sidebar |")]
    assert len(line) == 1
    first = re.search(r"\d\.\d\d", line[0]).group(0)
    damaged = reference_text.replace(line[0], line[0].replace(first, "9.99", 1))
    problems = _contrast_problems(damaged, console_manifest())
    assert len(problems) == 1 and problems[0].startswith("the sidebar light is '9.99'")


# --- Nothing that must not be published ----------------------------------------------------

HYGIENE_PATTERNS = {
    "decision identifier": r"\b(?:OD|D)-\d{1,3}\b",
    "phase number": r"\bPhase\s+\d+",
    "requirement identifier": r"\bCON-\d+",
    "threat identifier": r"\bT-\d+(?:-\d+)+",
    "plan artefact": r"\b\d+(?:\.\d+)?-\d+-(?:PLAN|SUMMARY|CONTEXT|RESEARCH)",
    "plan number": r"\b[Pp]lan\s+\d+-\d+",
    "web address": r"://",
    "MAC address": r"\b[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b",
    "e-mail address": r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+",
}


def _hygiene_problems(text):
    return ["%s: %s" % (name, hit.group(0)) for name, pattern in HYGIENE_PATTERNS.items()
            for hit in re.finditer(pattern, text)]


def test_the_reference_holds_no_identifier_address_or_mail(reference_text):
    assert _hygiene_problems(reference_text) == []


@pytest.mark.parametrize("sentence, expected", [
    ("The rule of D-31 applies.", "decision identifier: D-31"),
    ("Owner question OD-16.", "decision identifier: OD-16"),
    ("Shipped in Phase 79.", "phase number: Phase 79"),
    ("Requirement CON-04.", "requirement identifier: CON-04"),
    ("Threat T-79-21.", "threat identifier: T-79-21"),
    ("See 79-08-PLAN.md.", "plan artefact: 79-08-PLAN"),
    ("Done in plan 79-07.", "plan number: plan 79-07"),
    ("See https://example.test/x.", "web address: ://"),
    ("Frame aa:bb:cc:00:00:01 here.", "MAC address: aa:bb:cc:00:00:01"),
    ("Write to someone@example.test.", "e-mail address: someone@example.test"),
])
def test_each_kind_of_forbidden_text_is_reported_by_name(reference_text, sentence, expected):
    assert _hygiene_problems(reference_text + "\n" + sentence + "\n") == [expected]


# --- The other references point at the Console reference ------------------------------------

POINTING_REFERENCES = (
    "tokens-and-theming.md", "accessibility.md", "navigation.md", "components.md", "page-patterns.md")


@pytest.mark.parametrize("name", POINTING_REFERENCES)
def test_each_reference_with_a_console_part_links_the_console_reference(name):
    text = _read(os.path.join(REFERENCES_DIR, name))
    targets = [target for _label, target in _links(text) if target.startswith("console.md")]
    assert targets, "%s has no link to console.md" % name
    assert _link_problems(text, REFERENCES_DIR, only=lambda target: "console.md" in target) == []
