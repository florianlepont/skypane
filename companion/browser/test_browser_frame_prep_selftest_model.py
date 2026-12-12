# SPDX-License-Identifier: AGPL-3.0-only
"""What the page makes of the lines a freshly written frame prints, in a real
Chromium: the served self-test module's line splitter and parser.

The console is an untrusted channel. The parser accepts only the lines the
firmware prints (the same golden fixture the firmware host test prints, read
here from the repository), turns each into a small record of fixed words and
bounded integers, and turns every other line, however hostile, into nothing.
No record ever carries text taken from the console.

The served module is imported by URL in a page; the tests pass lines in and
read records out. Nothing reads JavaScript source.
"""
import json
import pathlib

import pytest

pytestmark = pytest.mark.browser

SELFTEST_MODULE = "/static/frame-prep/selftest.js"
FIXTURE = pathlib.Path(__file__).resolve().parents[2] / "firmware" / "tests" / "fixtures" / (
    "selftest_lines.txt")
LINE_CAP = 200
PREFIX = "SKYPANE-SELFTEST v1"

# Every string a record may hold.
ALLOWED_WORDS = {
    "start", "end", "wifi", "battery", "display", "other_version",
    "ok", "failed", "none", "init", "timeout", "busy", "v1",
}

_MODULE_JS = """async (arg) => {
  const model = await import(%(module)s);
  %(body)s
}"""


def _read_cases():
    """The cases of the golden fixture: name, readings, expected words, lines."""
    cases = []
    current = None
    for raw in FIXTURE.read_text(encoding="utf-8").splitlines():
        if raw.startswith("# case "):
            current = {"name": raw[len("# case "):].strip(), "in": "", "expect": "",
                       "lines": []}
            cases.append(current)
        elif current is None or not raw.strip():
            continue
        elif raw.startswith("# in "):
            current["in"] = raw[len("# in "):].strip()
        elif raw.startswith("# expect "):
            current["expect"] = raw[len("# expect "):].strip()
        elif not raw.startswith("#"):
            current["lines"].append(raw)
    assert cases, "the golden fixture holds no case"
    return cases


CASES = _read_cases()


def _fields(text):
    """`a=b c=d` as a dict."""
    return dict(item.split("=", 1) for item in text.split())


def _expected_verdicts(case):
    """The verdict words of a case's expect line, in the page's words."""
    words = _fields(case["expect"])
    display = words["display"].split(":")
    return {
        "wifi": "ok" if words["wifi"] == "ok" else "failed",
        "battery": "ok" if words["battery"] == "ok" else "failed",
        "display": "ok" if display[0] == "ok" else "failed",
        "display_reason": display[1] if len(display) > 1 else "none",
    }


def _expected_record(line):
    """The record a firmware line must parse to, derived from its own words."""
    words = line.split(" ")
    kind = words[2]
    if kind == "start":
        return {"kind": "start", "version": "v1"}
    if kind == "end":
        return {"kind": "end"}
    verdict = "ok" if words[3] == "ok" else "failed"
    fields = _fields(" ".join(words[4:]))
    if kind == "wifi":
        best = int(fields["best"]) if "best" in fields else None
        return {"kind": "wifi", "verdict": verdict, "count": int(fields["n"]), "best": best}
    if kind == "battery":
        return {"kind": "battery", "verdict": verdict, "millivolts": int(fields["mv"])}
    return {"kind": "display", "verdict": verdict, "reason": fields.get("why", "none")}


@pytest.fixture(scope="module")
def module_server(module_app_server_factory):
    return module_app_server_factory()


@pytest.fixture
def modules(new_context, module_server):
    """A page on which the served modules can be imported by URL."""
    page = new_context().new_page()
    page.goto(module_server.url("/static/style.css"))
    return page


def _run(page, body, arg=None):
    """Run `body` (a function body) with the served module as `model` and `arg`."""
    script = _MODULE_JS % {"module": json.dumps(SELFTEST_MODULE), "body": body}
    return page.evaluate(script, arg)


def _parse(page, lines):
    return _run(page, "return arg.map((line) => model.parseLine(line));", lines)


def _split(page, chunks):
    """What a fresh splitter emits for each chunk, in order."""
    return _run(page, """
      const split = model.createLineSplitter();
      return arg.map((chunk) => split(chunk));""", chunks)


# ---- the golden fixture -----------------------------------------------------


def test_fixture_holds_cases_for_both_boards_and_every_display_word():
    boards = {case["in"].split()[0] for case in CASES}
    assert boards == {"board=ee02", "board=second"}
    reasons = {_expected_verdicts(case)["display_reason"] for case in CASES}
    assert reasons == {"none", "init", "timeout", "busy"}
    assert len(CASES) >= 23


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_parse_fixture_case_gives_the_expected_records_and_verdict_words(modules, case):
    records = _parse(modules, case["lines"])
    assert records == [_expected_record(line) for line in case["lines"]]
    verdicts = _expected_verdicts(case)
    by_kind = {record["kind"]: record for record in records}
    assert [record["kind"] for record in records] == [
        "start", "wifi", "battery", "display", "end"]
    assert by_kind["wifi"]["verdict"] == verdicts["wifi"]
    assert by_kind["battery"]["verdict"] == verdicts["battery"]
    assert by_kind["display"]["verdict"] == verdicts["display"]
    assert by_kind["display"]["reason"] == verdicts["display_reason"]


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_parse_fixture_case_numbers_are_the_readings_the_case_started_from(modules, case):
    readings = _fields(case["in"])
    networks, best = (int(part) for part in readings["wifi"].split(","))
    millivolts = int(readings["battery"].split(",")[0])
    records = {record["kind"]: record for record in _parse(modules, case["lines"])}
    assert records["wifi"]["count"] == networks
    assert records["wifi"]["best"] == (best if networks else None)
    assert records["battery"]["millivolts"] == millivolts


def test_parse_fixture_lines_survive_the_splitter_and_carriage_returns(modules):
    text = "".join(line + "\r\n" for case in CASES for line in case["lines"])
    lines = _run(modules, """
      const split = model.createLineSplitter();
      return split(arg).map((line) => model.parseLine(line));""", text)
    assert len(lines) == sum(len(case["lines"]) for case in CASES)
    assert all(record is not None for record in lines)


# ---- the splitter -----------------------------------------------------------


def test_split_joins_a_line_across_chunks_and_holds_a_partial_line(modules):
    assert _split(modules, ["SKYPANE-SEL", "FTEST v1 st", "art", "\nnext", "\n"]) == [
        [], [], [], ["SKYPANE-SELFTEST v1 start"], ["next"]]


def test_split_emits_every_line_of_one_chunk_in_order(modules):
    assert _split(modules, ["a\nb\n\nc"]) == [["a", "b", "", ]]
    assert _split(modules, ["a\nb\n\nc", "\n"]) == [["a", "b", ""], ["c"]]


def test_split_drops_carriage_returns_wherever_they_fall(modules):
    assert _split(modules, ["ab\r\ncd\r", "\n", "\r\r\n"]) == [["ab"], ["cd"], [""]]


def test_split_discards_a_line_over_the_cap_whole_and_recovers_at_the_next_newline(modules):
    cap = _run(modules, "return model.MAX_LINE_CHARS;")
    assert cap == LINE_CAP
    exact = "x" * LINE_CAP
    over = "y" * (LINE_CAP + 1)
    assert _split(modules, [exact + "\n", over + "\n", "after\n"]) == [
        [exact], [], ["after"]]


def test_split_a_long_line_arriving_in_pieces_is_discarded_and_the_next_one_kept(modules):
    pieces = ["z" * 90] * 4 + ["z" * 5 + "\nkept\n"]
    assert _split(modules, pieces) == [[], [], [], [], ["kept"]]


def test_split_never_holds_more_than_the_cap_however_much_arrives_without_a_newline(modules):
    held = _run(modules, """
      const split = model.createLineSplitter();
      let emitted = 0;
      for (let i = 0; i < 2000; i++) emitted += split("q".repeat(1000)).length;
      const after = split("\\nok\\n");
      return { emitted, after };""")
    assert held == {"emitted": 0, "after": ["ok"]}


def test_split_ignores_a_chunk_that_is_not_text(modules):
    assert _run(modules, """
      const split = model.createLineSplitter();
      return [split(null), split(undefined), split(42), split({}), split("a\\n")];""") == [
        [], [], [], [], ["a"]]


# ---- the parser: what it accepts --------------------------------------------


@pytest.mark.parametrize("line,record", [
    (PREFIX + " start", {"kind": "start", "version": "v1"}),
    (PREFIX + " end", {"kind": "end"}),
    (PREFIX + " wifi ok n=12 best=-48",
     {"kind": "wifi", "verdict": "ok", "count": 12, "best": -48}),
    (PREFIX + " wifi fail n=0", {"kind": "wifi", "verdict": "failed", "count": 0, "best": None}),
    (PREFIX + " battery ok mv=4098", {"kind": "battery", "verdict": "ok", "millivolts": 4098}),
    (PREFIX + " battery fail mv=0", {"kind": "battery", "verdict": "failed", "millivolts": 0}),
    (PREFIX + " display ok", {"kind": "display", "verdict": "ok", "reason": "none"}),
    (PREFIX + " display fail why=init",
     {"kind": "display", "verdict": "failed", "reason": "init"}),
    (PREFIX + " display fail why=timeout",
     {"kind": "display", "verdict": "failed", "reason": "timeout"}),
    (PREFIX + " display fail why=busy",
     {"kind": "display", "verdict": "failed", "reason": "busy"}),
])
def test_parse_valid_line_gives_its_record(modules, line, record):
    assert _parse(modules, [line]) == [record]


@pytest.mark.parametrize("line,record", [
    (PREFIX + " wifi ok n=999 best=-127",
     {"kind": "wifi", "verdict": "ok", "count": 999, "best": -127}),
    (PREFIX + " wifi ok n=1 best=-1", {"kind": "wifi", "verdict": "ok", "count": 1, "best": -1}),
    (PREFIX + " battery ok mv=99999",
     {"kind": "battery", "verdict": "ok", "millivolts": 99999}),
    (PREFIX + " wifi fail n=3 best=-70",
     {"kind": "wifi", "verdict": "failed", "count": 3, "best": -70}),
])
def test_parse_numbers_at_their_bounds_are_accepted(modules, line, record):
    assert _parse(modules, [line]) == [record]


def test_parse_a_start_of_another_version_is_a_version_mismatch_with_no_text(modules):
    records = _parse(modules, [
        "SKYPANE-SELFTEST v2 start", "SKYPANE-SELFTEST v9 start", "SKYPANE-SELFTEST v100 start"])
    assert records == [{"kind": "other_version"}] * 3


@pytest.mark.parametrize("line", [
    "SKYPANE-SELFTEST v2 wifi ok n=1 best=-5",
    "SKYPANE-SELFTEST v2 end",
    "SKYPANE-SELFTEST v2 start extra",
    "SKYPANE-SELFTEST v1000 start",
    "SKYPANE-SELFTEST vx start",
    "SKYPANE-SELFTEST 1 start",
    "SKYPANE-SELFTEST v start",
])
def test_parse_other_version_lines_other_than_a_clean_start_are_nothing(modules, line):
    assert _parse(modules, [line]) == [None]


# ---- the parser: what it refuses ---------------------------------------------


@pytest.mark.parametrize("line", [
    PREFIX + " display maybe",
    PREFIX + " display unchecked",
    PREFIX + " display okay",
    PREFIX + " display fail",
    PREFIX + " display fail why=maybe",
    PREFIX + " display fail why=",
    PREFIX + " display fail why=Init",
    PREFIX + " display ok why=init",
    PREFIX + " display ok why=none",
    PREFIX + " display fail reason=init",
    PREFIX + " display fail why=init why=busy",
    PREFIX + " display",
    PREFIX + " display OK",
])
def test_parse_display_words_are_a_closed_set(modules, line):
    assert _parse(modules, [line]) == [None]


@pytest.mark.parametrize("line", [
    "",
    " ",
    "start",
    "SKYPANE-SELFTEST",
    "SKYPANE-SELFTEST v1",
    "SKYPANE-SELFTEST v1 ",
    "skypane-selftest v1 start",
    "SKYPANE-SELFTEST v1 START",
    "SKYPANE-SELFTEST  v1 start",
    "SKYPANE-SELFTEST v1  start",
    " SKYPANE-SELFTEST v1 start",
    "SKYPANE-SELFTEST v1 start ",
    "SKYPANE-SELFTEST v1 start now",
    "SKYPANE-SELFTEST v1 end now",
    "XSKYPANE-SELFTEST v1 start",
    "SKYPANE-SELFTEST-X v1 start",
    "SKYPANE-SELFTEST v1 storage ok",
    "SKYPANE-SELFTEST v1 name ok",
    "SKYPANE-SELFTEST v1 wifi",
    "SKYPANE-SELFTEST v1 wifi ok",
    "SKYPANE-SELFTEST v1 wifi good n=1 best=-5",
    "SKYPANE-SELFTEST v1 wifi ok n=1",
    "SKYPANE-SELFTEST v1 wifi ok best=-5 n=1",
    "SKYPANE-SELFTEST v1 wifi ok n=1 best=-5 n=2",
    "SKYPANE-SELFTEST v1 wifi ok n=1 best=-5 ssid=home",
    "SKYPANE-SELFTEST v1 wifi ok n=0 best=-5",
    "SKYPANE-SELFTEST v1 wifi ok n=0",
    "SKYPANE-SELFTEST v1 wifi fail n=0 best=-5",
    "SKYPANE-SELFTEST v1 wifi fail n=",
    "SKYPANE-SELFTEST v1 wifi fail n=x",
    "SKYPANE-SELFTEST v1 wifi fail n=1.5 best=-5",
    "SKYPANE-SELFTEST v1 wifi fail n=+1 best=-5",
    "SKYPANE-SELFTEST v1 wifi fail n=-1 best=-5",
    "SKYPANE-SELFTEST v1 wifi fail n=01 best=-5",
    "SKYPANE-SELFTEST v1 wifi fail n=1e2 best=-5",
    "SKYPANE-SELFTEST v1 wifi ok n=1000 best=-5",
    "SKYPANE-SELFTEST v1 wifi ok n=1 best=0",
    "SKYPANE-SELFTEST v1 wifi ok n=1 best=5",
    "SKYPANE-SELFTEST v1 wifi ok n=1 best=-128",
    "SKYPANE-SELFTEST v1 wifi ok n=1 best=-0",
    "SKYPANE-SELFTEST v1 wifi ok n=1 best=--5",
    "SKYPANE-SELFTEST v1 wifi ok n=1 best=-05",
    "SKYPANE-SELFTEST v1 wifi ok n=1 best=-",
    "SKYPANE-SELFTEST v1 battery ok",
    "SKYPANE-SELFTEST v1 battery ok mv=0",
    "SKYPANE-SELFTEST v1 battery ok mv=-1",
    "SKYPANE-SELFTEST v1 battery ok mv=100000",
    "SKYPANE-SELFTEST v1 battery ok mv=4098.5",
    "SKYPANE-SELFTEST v1 battery ok mv=04098",
    "SKYPANE-SELFTEST v1 battery ok mv=4098 mv=4098",
    "SKYPANE-SELFTEST v1 battery ok volts=4098",
    "SKYPANE-SELFTEST v1 battery detected mv=4098",
    "SKYPANE-SELFTEST v1 battery ok mv=4098 name=cell",
    "SKYPANE-SELFTEST v1 battery ok mv=0x10",
    "SKYPANE-SELFTEST v1 battery ok mv=١٢٣",
    "SKYPANE-SELFTEST v1 battery ok mv=４０９８",
])
def test_parse_a_line_outside_the_grammar_is_nothing(modules, line):
    assert _parse(modules, [line]) == [None]


def test_parse_a_line_over_the_firmwares_line_length_is_nothing(modules):
    padded = PREFIX + " display ok" + " " * 60
    assert _parse(modules, [padded, "SKYPANE-SELFTEST v1 end" + "x" * 500]) == [None, None]


def test_parse_a_line_that_is_not_a_string_is_nothing(modules):
    assert _run(modules, """
      return [null, undefined, 5, {}, [], ["a"], true].map((v) => model.parseLine(v));""") == [
        None] * 7


# ---- hostile input -----------------------------------------------------------


HOSTILE = [
    "\x00",
    PREFIX + " start\x00",
    "\x00" + PREFIX + " start",
    PREFIX + " start\x1b[2J",
    "\x1b[31m" + PREFIX + " end",
    PREFIX + " start\r",
    PREFIX + " start\t",
    PREFIX + " wifi ok n=1\tbest=-5",
    "<script>alert(1)</script>",
    PREFIX + " <img src=x onerror=alert(1)>",
    PREFIX + " display fail why=<b>init</b>",
    PREFIX + " battery ok mv=4098;DROP TABLE",
    PREFIX + " battery ok mv=4098&amp;",
    PREFIX + " wifi ok n=\"1\" best=-5",
    "javascript:alert(1)",
    "../../etc/passwd",
    "%s%s%s%n",
    "{{7*7}}",
    "${7*7}",
    "‮" + PREFIX + " start",
    PREFIX + " stаrt",
    PREFIX + " start ",
    PREFIX + " start ",
    PREFIX + " start﻿",
    "SKYPANE‑SELFTEST v1 start",
    "😀",
    "\u0000" * 300,
    "A" * 100000,
    " " * 100000,
    ("SKYPANE-SELFTEST v1 start " * 5000),
    "=" * 5000,
    "-" * 5000,
    "\n",
    "\r\n",
    "\\n",
    "constructor",
    "__proto__",
    PREFIX + " __proto__ ok",
    PREFIX + " constructor ok n=1 best=-1",
    PREFIX + " toString",
]


def test_hostile_lines_return_nothing_and_never_throw(modules):
    out = _run(modules, """
      const extra = ["\\ud800", "\\udc00x", "a\\ud800b", "x".repeat(1 << 20)];
      const results = [];
      for (const line of arg.concat(extra)) {
        try { results.push(model.parseLine(line)); } catch (error) { results.push("threw"); }
      }
      return results;""", HOSTILE)
    assert out == [None] * (len(HOSTILE) + 4)


def test_hostile_text_through_the_splitter_and_parser_gives_nothing_but_a_clean_start(modules):
    # The one hostile entry that survives is a start marker that ended in a
    # carriage return: the splitter drops carriage returns, so it is the
    # firmware's own line.
    chunks = ["\n".join(HOSTILE[:20]) + "\n", "\x00\x00\n", "A" * 5000, "\n", "‮\n"]
    records = _run(modules, """
      const split = model.createLineSplitter();
      const out = [];
      for (const chunk of arg) for (const line of split(chunk)) out.push(model.parseLine(line));
      return out;""", chunks)
    assert records
    assert [record for record in records if record is not None] == [
        {"kind": "start", "version": "v1"}]


def test_hostile_marker_text_is_in_no_record(modules):
    marker = "MARKER-HOSTILE-9917"
    hostile = [
        PREFIX + " wifi ok n=1 best=-5 " + marker,
        PREFIX + " display fail why=" + marker,
        PREFIX + " battery ok mv=" + marker,
        marker, PREFIX + " " + marker,
        "SKYPANE-SELFTEST v2 start " + marker,
    ]
    records = _parse(modules, hostile + [PREFIX + " start"])
    assert records[:-1] == [None] * len(hostile)
    assert marker not in json.dumps(records)


def test_no_text_out_every_string_a_record_holds_is_a_fixed_word(modules):
    lines = [line for case in CASES for line in case["lines"]]
    lines += ["SKYPANE-SELFTEST v3 start"] + HOSTILE[:12]
    records = [record for record in _parse(modules, lines) if record is not None]
    assert len(records) > 100
    seen = set()
    for record in records:
        for value in record.values():
            if isinstance(value, str):
                seen.add(value)
            else:
                assert value is None or isinstance(value, int)
    assert seen <= ALLOWED_WORDS
