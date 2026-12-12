# SPDX-License-Identifier: AGPL-3.0-only
"""What the page makes of the lines a freshly written frame prints, in a real
Chromium: the served self-test module's line splitter, parser and state model.

The console is an untrusted channel. The parser accepts only the lines the
firmware prints (the same golden fixture the firmware host test prints, read
here from the repository), turns each into a small record of fixed words and
bounded integers, and turns every other line, however hostile, into nothing.
No record ever carries text taken from the console.

The state model turns the lines, the reader's events and the time (always an
argument, never a clock) into one of seven states with a reason, three check
records and the failed checks. A run that ends with no complete block (no start
marker, a board that vanished, a release of another version) is never a failed
check.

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


# ---- the state model --------------------------------------------------------

STATES = {"waiting", "running", "passed", "failed", "not_reported", "lost", "skipped"}
REASONS = {"none", "no_marker", "version", "device_lost", "never_back", "timeout"}
CHECK_NAMES = ("wifi", "battery", "display")
SNAPSHOT_WORDS = STATES | REASONS | {
    "ok", "failed", "unknown", "init", "timeout", "busy", "none", "wifi", "battery", "display"}
SNAPSHOT_KEYS = {
    "state", "reason", "checks", "failedChecks", "confirmed", "canRerun", "canContinueAnyway"}

_DRIVE_JS = """
  const test = model.createSelfTest(arg.options || {});
  const out = [];
  for (const [op, a, b] of arg.steps) {
    if (op === "opened") test.opened(a);
    else if (op === "feed") test.feed(a, b);
    else if (op === "tick") test.tick(a);
    else if (op === "lost") test.readerLost(a);
    else if (op === "gone") test.readerGone(a);
    else if (op === "skip") test.skip();
    else if (op === "rerun") test.rerun(a);
    else if (op === "confirm") test.confirm(a);
    out.push({ snapshot: test.snapshot(), deadline: test.nextDeadline() });
  }
  return out;"""


def _drive(page, steps, options=None):
    """Run the steps on a fresh model; return the snapshot and next deadline after each."""
    return _run(page, _DRIVE_JS, {"steps": steps, "options": options or {}})


def _last(page, steps, options=None):
    return _drive(page, steps, options)[-1]["snapshot"]


def _constants(page):
    return _run(page, """
      return { noMarker: model.NO_MARKER_WAIT_MS, completion: model.COMPLETION_WAIT_MS };""")


def _block(wifi="ok", battery="ok", display="ok", end=True):
    """A block of lines in the firmware's words, one verdict per check."""
    wifi_line = {"ok": " wifi ok n=12 best=-48", "fail": " wifi fail n=0"}[wifi]
    battery_line = {"ok": " battery ok mv=4098", "fail": " battery fail mv=3012"}[battery]
    display_line = {"ok": " display ok", "init": " display fail why=init",
                    "timeout": " display fail why=timeout",
                    "busy": " display fail why=busy"}[display]
    lines = [PREFIX + " start", PREFIX + wifi_line, PREFIX + battery_line, PREFIX + display_line]
    if end:
        lines.append(PREFIX + " end")
    return "".join(line + "\n" for line in lines)


def _checks(snapshot):
    return {name: snapshot["checks"][name]["verdict"] for name in CHECK_NAMES}


def _no_result(snapshot):
    assert snapshot["failedChecks"] == []
    assert _checks(snapshot) == dict.fromkeys(CHECK_NAMES, "unknown")


def test_model_starts_waiting_with_no_result_and_no_deadline(modules):
    first = _drive(modules, [["tick", 0]])[0]
    snapshot = first["snapshot"]
    assert (snapshot["state"], snapshot["reason"]) == ("waiting", "none")
    _no_result(snapshot)
    assert snapshot["confirmed"] == [] and snapshot["canContinueAnyway"] is False
    assert first["deadline"] is None


def test_model_default_timers_are_named_and_cover_what_the_bench_saw(modules):
    timers = _constants(modules)
    # The first complete block reached the page 4291 ms after the restart.
    assert timers["noMarker"] > 4291
    # The board prints its block again every 2000 ms.
    assert timers["completion"] > 2000
    assert _drive(modules, [["opened", 1000]], {"noMarkerWaitMs": 7000})[0]["deadline"] == 8000
    assert _drive(modules, [["opened", 1000]], {"noMarkerWaitMs": -5})[0]["deadline"] == (
        1000 + timers["noMarker"])


def test_model_a_start_marker_moves_waiting_to_running(modules):
    timers = _constants(modules)
    step = _drive(modules, [["opened", 100], ["feed", PREFIX + " start\n", 500]])[1]
    assert step["snapshot"]["state"] == "running"
    assert step["deadline"] == 500 + timers["completion"]


def test_model_a_second_start_discards_the_partial_block_and_keeps_running(modules):
    steps = [
        ["feed", PREFIX + " start\n" + PREFIX + " wifi fail n=0\n", 0],
        ["feed", PREFIX + " start\n" + PREFIX + " battery ok mv=4098\n"
         + PREFIX + " display ok\n" + PREFIX + " end\n", 10],
    ]
    snapshot = _last(modules, steps)
    assert snapshot["state"] == "running"
    _no_result(snapshot)
    snapshot = _last(modules, steps + [["feed", _block(), 20]])
    assert snapshot["state"] == "passed"


def test_model_check_lines_before_a_start_and_after_an_end_are_ignored(modules):
    before = PREFIX + " wifi ok n=12 best=-48\n" + PREFIX + " battery ok mv=4098\n" + (
        PREFIX + " display ok\n" + PREFIX + " end\n")
    snapshot = _last(modules, [["feed", before, 0]])
    assert snapshot["state"] == "waiting"
    # After an end that closed a truncated block, more check lines are not a block.
    after = PREFIX + " start\n" + PREFIX + " wifi ok n=1 best=-9\n" + PREFIX + " end\n" + (
        PREFIX + " battery ok mv=4098\n" + PREFIX + " display ok\n" + PREFIX + " end\n")
    snapshot = _last(modules, [["feed", after, 0]])
    assert snapshot["state"] == "running"
    _no_result(snapshot)


def test_model_a_whole_clean_block_passes_with_its_three_values(modules):
    snapshot = _last(modules, [["opened", 0], ["feed", _block(), 100]])
    assert (snapshot["state"], snapshot["reason"]) == ("passed", "none")
    assert snapshot["checks"] == {
        "wifi": {"verdict": "ok", "count": 12, "best": -48},
        "battery": {"verdict": "ok", "millivolts": 4098},
        "display": {"verdict": "ok", "reason": "none"},
    }
    assert snapshot["failedChecks"] == []
    assert snapshot["canContinueAnyway"] is False


def test_model_check_lines_out_of_order_are_accepted(modules):
    lines = _block(end=False).split("\n")[:-1]
    shuffled = [lines[0], lines[3], lines[1], lines[2], PREFIX + " end"]
    snapshot = _last(modules, [["feed", "\n".join(shuffled) + "\n", 0]])
    assert snapshot["state"] == "passed"
    assert snapshot["checks"]["display"]["verdict"] == "ok"
    assert snapshot["checks"]["wifi"]["count"] == 12


def test_model_a_failed_display_fails_the_run_and_lists_the_display_only(modules):
    snapshot = _last(modules, [["feed", _block(display="init"), 0]])
    assert snapshot["state"] == "failed"
    assert snapshot["failedChecks"] == [{"check": "display", "reason": "init"}]
    assert _checks(snapshot) == {"wifi": "ok", "battery": "ok", "display": "failed"}
    assert snapshot["checks"]["display"]["reason"] == "init"


@pytest.mark.parametrize("reason", ["init", "timeout", "busy"])
def test_model_every_display_reason_word_reaches_the_failed_list(modules, reason):
    snapshot = _last(modules, [["feed", _block(display=reason), 0]])
    assert snapshot["failedChecks"] == [{"check": "display", "reason": reason}]


def test_model_failed_checks_come_in_the_fixed_order_with_their_reason_words(modules):
    reversed_block = "\n".join([
        PREFIX + " start", PREFIX + " display fail why=busy", PREFIX + " battery fail mv=3012",
        PREFIX + " wifi fail n=0", PREFIX + " end"]) + "\n"
    snapshot = _last(modules, [["feed", reversed_block, 0]])
    assert snapshot["state"] == "failed"
    assert snapshot["failedChecks"] == [
        {"check": "wifi", "reason": "none"},
        {"check": "battery", "reason": "none"},
        {"check": "display", "reason": "busy"},
    ]
    assert snapshot["checks"]["battery"] == {"verdict": "failed", "millivolts": 3012}
    assert snapshot["checks"]["wifi"] == {"verdict": "failed", "count": 0, "best": None}


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_model_fixture_case_ends_in_the_verdicts_the_case_expects(modules, case):
    text = "".join(line + "\n" for line in case["lines"])
    snapshot = _last(modules, [["opened", 0], ["feed", text, 50]])
    verdicts = _expected_verdicts(case)
    expected_failed = [name for name in CHECK_NAMES if verdicts[name] == "failed"]
    assert snapshot["state"] == ("failed" if expected_failed else "passed")
    assert _checks(snapshot) == {name: verdicts[name] for name in CHECK_NAMES}
    assert [item["check"] for item in snapshot["failedChecks"]] == expected_failed
    assert snapshot["checks"]["display"]["reason"] == verdicts["display_reason"]
    assert set(snapshot) == SNAPSHOT_KEYS


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_model_fixture_case_survives_one_byte_chunks(modules, case):
    text = "".join(line + "\r\n" for line in case["lines"])
    steps = [["feed", character, 10] for character in text]
    snapshot = _last(modules, steps)
    assert snapshot["state"] in ("passed", "failed")
    verdicts = _expected_verdicts(case)
    assert _checks(snapshot) == {name: verdicts[name] for name in CHECK_NAMES}


def test_model_a_block_cut_short_is_discarded_and_the_model_keeps_running(modules):
    cut = PREFIX + " start\n" + PREFIX + " wifi ok n=12 best=-48\n" + PREFIX + " end\n"
    snapshot = _last(modules, [["feed", cut, 0]])
    assert snapshot["state"] == "running"
    _no_result(snapshot)
    # The next whole block still gives the result.
    assert _last(modules, [["feed", cut, 0], ["feed", _block(), 5]])["state"] == "passed"


def test_model_a_check_printed_twice_in_one_block_discards_the_block(modules):
    twice = PREFIX + " start\n" + PREFIX + " wifi ok n=12 best=-48\n" + (
        PREFIX + " wifi fail n=0\n" + PREFIX + " battery ok mv=4098\n"
        + PREFIX + " display ok\n" + PREFIX + " end\n")
    snapshot = _last(modules, [["feed", twice, 0]])
    assert snapshot["state"] == "running"
    _no_result(snapshot)


def test_model_after_a_result_further_blocks_change_nothing(modules):
    steps = [["feed", _block(), 0], ["feed", _block(wifi="fail", display="busy"), 5],
             ["tick", 10**9], ["lost", 10**9 + 1], ["gone", 10**9 + 2]]
    snapshots = [step["snapshot"] for step in _drive(modules, steps)]
    assert {snapshot["state"] for snapshot in snapshots} == {"passed"}
    assert all(snapshot == snapshots[0] for snapshot in snapshots)
    failed = _drive(modules, [["feed", _block(wifi="fail"), 0], ["feed", _block(), 5]])
    assert failed[1]["snapshot"] == failed[0]["snapshot"]
    assert failed[1]["snapshot"]["state"] == "failed"


# ---- the timers ---------------------------------------------------------------


def test_model_no_marker_ends_as_not_reported_at_the_wait_from_the_readers_open(modules):
    wait = _constants(modules)["noMarker"]
    steps = [["opened", 1000], ["tick", 1000 + wait - 1], ["tick", 1000 + wait]]
    before, at = _drive(modules, steps)[1:]
    assert before["snapshot"]["state"] == "waiting"
    assert before["deadline"] == 1000 + wait
    assert (at["snapshot"]["state"], at["snapshot"]["reason"]) == ("not_reported", "no_marker")
    _no_result(at["snapshot"])
    assert at["deadline"] is None


def test_model_the_no_marker_wait_starts_when_the_reader_opens_not_at_the_first_call(modules):
    wait = _constants(modules)["noMarker"]
    steps = [["tick", 0], ["feed", "noise\n", 1], ["opened", 20000],
             ["tick", 20000 + wait - 1]]
    assert _drive(modules, steps)[-1]["snapshot"]["state"] == "waiting"
    steps.append(["tick", 20000 + wait])
    assert _drive(modules, steps)[-1]["snapshot"]["state"] == "not_reported"


def test_model_no_wait_runs_before_the_reader_has_opened(modules):
    steps = [["tick", 0], ["tick", 10**9]]
    step = _drive(modules, steps)[-1]
    assert step["snapshot"]["state"] == "waiting" and step["deadline"] is None


def test_model_a_start_before_the_deadline_prevents_not_reported(modules):
    wait = _constants(modules)["noMarker"]
    steps = [["opened", 0], ["feed", PREFIX + " start\n", wait - 1], ["tick", wait + 10]]
    assert _drive(modules, steps)[-1]["snapshot"]["state"] == "running"


def test_model_a_start_that_arrives_at_the_deadline_is_too_late(modules):
    wait = _constants(modules)["noMarker"]
    steps = [["opened", 0], ["feed", PREFIX + " start\n", wait]]
    snapshot = _drive(modules, steps)[-1]["snapshot"]
    assert (snapshot["state"], snapshot["reason"]) == ("not_reported", "no_marker")


def test_model_a_start_without_a_complete_block_ends_as_lost_at_the_completion_wait(modules):
    wait = _constants(modules)["completion"]
    steps = [["opened", 0], ["feed", PREFIX + " start\n" + PREFIX + " wifi fail n=0\n", 3000],
             ["tick", 3000 + wait - 1], ["tick", 3000 + wait]]
    before, at = _drive(modules, steps)[2:]
    assert before["snapshot"]["state"] == "running"
    assert before["deadline"] == 3000 + wait
    assert (at["snapshot"]["state"], at["snapshot"]["reason"]) == ("lost", "timeout")
    _no_result(at["snapshot"])


def test_model_the_completion_wait_runs_from_the_first_start_not_the_latest(modules):
    wait = _constants(modules)["completion"]
    steps = [["feed", PREFIX + " start\n", 0], ["feed", PREFIX + " start\n", wait - 1],
             ["tick", wait]]
    assert _drive(modules, steps)[-1]["snapshot"]["state"] == "lost"


def test_model_a_result_that_comes_in_time_stops_the_timer(modules):
    wait = _constants(modules)["completion"]
    steps = [["feed", _block(), 0], ["tick", wait + 5]]
    step = _drive(modules, steps)[-1]
    assert step["snapshot"]["state"] == "passed" and step["deadline"] is None


# ---- the reader's events ------------------------------------------------------


def test_model_a_lost_reader_before_any_start_is_not_reported_not_a_failure(modules):
    snapshot = _last(modules, [["opened", 0], ["feed", "noise\n", 5], ["lost", 10]])
    assert snapshot["state"] == "not_reported"
    assert snapshot["reason"] == "device_lost"
    _no_result(snapshot)
    assert snapshot["canRerun"] is True and snapshot["canContinueAnyway"] is False


def test_model_a_lost_reader_after_a_start_and_before_the_result_is_lost(modules):
    steps = [["opened", 0], ["feed", PREFIX + " start\n" + PREFIX + " wifi fail n=0\n", 5],
             ["lost", 10]]
    snapshot = _last(modules, steps)
    assert (snapshot["state"], snapshot["reason"]) == ("lost", "device_lost")
    _no_result(snapshot)


def test_model_a_gone_reader_is_lost_with_its_own_reason(modules):
    waiting = _last(modules, [["opened", 0], ["gone", 10]])
    running = _last(modules, [["feed", PREFIX + " start\n", 0], ["gone", 10]])
    for snapshot in (waiting, running):
        assert (snapshot["state"], snapshot["reason"]) == ("lost", "never_back")
        _no_result(snapshot)


@pytest.mark.parametrize("event", ["lost", "gone"])
def test_model_a_reader_event_after_a_final_state_changes_nothing(modules, event):
    for first in (_block(), _block(display="busy")):
        steps = [["feed", first, 0], [event, 5]]
        before, after = (step["snapshot"] for step in _drive(modules, steps))
        assert before == after
    steps = [["opened", 0], ["gone", 1], ["lost", 2]]
    assert _last(modules, steps)["state"] == "lost"
    assert _last(modules, steps)["reason"] == "never_back"


def test_model_a_start_of_another_version_is_not_reported_with_a_version_reason(modules):
    steps = [["opened", 0], ["feed", "SKYPANE-SELFTEST v2 start\nSKYPANE-SELFTEST v2 wifi ok\n", 5]]
    snapshot = _last(modules, steps)
    assert (snapshot["state"], snapshot["reason"]) == ("not_reported", "version")
    _no_result(snapshot)
    assert "v2" not in json.dumps(snapshot)
    # A version 1 block that follows changes nothing: the verdict was already given.
    assert _last(modules, steps + [["feed", _block(), 9]])["state"] == "not_reported"


def test_model_no_result_endings_are_never_a_failed_check(modules):
    wait = _constants(modules)
    endings = [
        [["opened", 0], ["tick", wait["noMarker"]]],
        [["opened", 0], ["lost", 1]],
        [["opened", 0], ["gone", 1]],
        [["feed", PREFIX + " start\n", 0], ["lost", 1]],
        [["feed", PREFIX + " start\n", 0], ["tick", wait["completion"]]],
        [["feed", "SKYPANE-SELFTEST v4 start\n", 0]],
        [["opened", 0], ["skip"]],
    ]
    for steps in endings:
        snapshot = _last(modules, steps)
        assert snapshot["state"] in {"not_reported", "lost", "skipped"}
        assert snapshot["state"] != "failed"
        _no_result(snapshot)
        assert snapshot["canContinueAnyway"] is False


# ---- skip and rerun -----------------------------------------------------------


@pytest.mark.parametrize("before", [[], [["feed", PREFIX + " start\n", 0]]])
def test_model_skip_from_waiting_or_running_is_final(modules, before):
    snapshots = _drive(modules, before + [["skip"], ["feed", _block(), 5], ["tick", 10**9],
                                          ["lost", 10**9], ["gone", 10**9], ["rerun", 20]])
    skipped = snapshots[len(before)]["snapshot"]
    assert (skipped["state"], skipped["reason"]) == ("skipped", "none")
    _no_result(skipped)
    assert all(step["snapshot"] == skipped for step in snapshots[len(before):])
    assert snapshots[-1]["deadline"] is None
    assert skipped["canRerun"] is False


@pytest.mark.parametrize("steps", [
    [["feed", _block(), 0], ["skip"]],
    [["feed", _block(display="busy"), 0], ["skip"]],
    [["opened", 0], ["gone", 1], ["skip"]],
    [["opened", 0], ["lost", 1], ["skip"]],
])
def test_model_skip_from_a_finished_state_changes_nothing(modules, steps):
    snapshots = _drive(modules, steps)
    assert snapshots[-1]["snapshot"] == snapshots[-2]["snapshot"]
    assert snapshots[-1]["snapshot"]["state"] != "skipped"


@pytest.mark.parametrize("ending", [
    [["feed", _block(), 0]],
    [["feed", _block(wifi="fail", display="busy"), 0]],
    [["opened", 0], ["lost", 1]],
    [["opened", 0], ["gone", 1]],
    [["feed", PREFIX + " start\n", 0], ["lost", 1]],
    [["feed", "SKYPANE-SELFTEST v3 start\n", 0]],
    [["opened", 0], ["tick", 10**9]],
])
def test_model_rerun_returns_to_waiting_clean_and_restarts_the_timers_from_the_time_given(
        modules, ending):
    wait = _constants(modules)["noMarker"]
    steps = ending + [["rerun", 90000]]
    step = _drive(modules, steps)[-1]
    snapshot = step["snapshot"]
    assert (snapshot["state"], snapshot["reason"]) == ("waiting", "none")
    _no_result(snapshot)
    assert snapshot["confirmed"] == []
    assert step["deadline"] == 90000 + wait
    after = _last(modules, steps + [["tick", 90000 + wait]])
    assert (after["state"], after["reason"]) == ("not_reported", "no_marker")


def test_model_rerun_forgets_the_partial_block_and_the_held_partial_line(modules):
    steps = [["feed", PREFIX + " start\n" + PREFIX + " wifi ok n=12 best=-48\n" + PREFIX
              + " battery ok mv=40", 0], ["lost", 1], ["rerun", 100],
             ["feed", "98\n" + PREFIX + " display ok\n" + PREFIX + " end\n", 110]]
    snapshot = _last(modules, steps)
    assert snapshot["state"] == "waiting"
    _no_result(snapshot)


def test_model_rerun_then_a_fresh_block_gives_a_new_result(modules):
    steps = [["feed", _block(display="timeout"), 0], ["rerun", 50], ["opened", 60],
             ["feed", _block(), 70]]
    snapshot = _last(modules, steps)
    assert snapshot["state"] == "passed" and snapshot["failedChecks"] == []


# ---- continuing past a failed check -------------------------------------------


def test_model_continue_anyway_needs_every_failed_check_confirmed_one_by_one(modules):
    two_failed = _block(wifi="fail", display="busy")
    steps = [["feed", two_failed, 0]]
    start = _last(modules, steps)
    assert start["canRerun"] is True
    assert start["canContinueAnyway"] is False and start["confirmed"] == []
    one = _last(modules, steps + [["confirm", "wifi"]])
    assert one["confirmed"] == ["wifi"] and one["canContinueAnyway"] is False
    both = _last(modules, steps + [["confirm", "wifi"], ["confirm", "display"]])
    assert both["confirmed"] == ["wifi", "display"] and both["canContinueAnyway"] is True
    assert both["state"] == "failed"
    assert both["failedChecks"] == start["failedChecks"]


def test_model_confirming_a_check_that_did_not_fail_or_is_unknown_does_nothing(modules):
    steps = [["feed", _block(display="busy"), 0], ["confirm", "wifi"], ["confirm", "battery"],
             ["confirm", "power"], ["confirm", None], ["confirm", "__proto__"]]
    snapshot = _last(modules, steps)
    assert snapshot["confirmed"] == [] and snapshot["canContinueAnyway"] is False
    assert _last(modules, [["feed", _block(), 0], ["confirm", "wifi"]])["confirmed"] == []
    assert _last(modules, [["opened", 0], ["confirm", "display"]])["confirmed"] == []


def test_model_confirmation_is_dropped_by_a_rerun(modules):
    steps = [["feed", _block(display="busy"), 0], ["confirm", "display"], ["rerun", 5],
             ["feed", _block(display="busy"), 6]]
    snapshot = _last(modules, steps)
    assert snapshot["confirmed"] == [] and snapshot["canContinueAnyway"] is False


def test_model_a_run_that_failed_a_check_can_always_be_run_again(modules):
    for block in (_block(wifi="fail"), _block(battery="fail"), _block(display="timeout")):
        assert _last(modules, [["feed", block, 0]])["canRerun"] is True


# ---- a reader that opens late ---------------------------------------------------


def test_model_a_late_reader_that_sees_a_block_from_the_middle_still_reaches_a_result(modules):
    block = _block()
    middle = block[block.index(PREFIX + " battery"):]
    steps = [["opened", 0], ["feed", "ifi ok n=12 best=-48\n" + middle, 100],
             ["feed", block, 2100]]
    first = _drive(modules, steps)
    assert first[1]["snapshot"]["state"] == "waiting"
    assert first[2]["snapshot"]["state"] == "passed"


def test_model_the_first_line_a_late_reader_sees_may_be_cut_in_the_middle(modules):
    steps = [["feed", "TEST v1 start\n", 0], ["feed", _block(), 10]]
    assert _last(modules, steps)["state"] == "passed"
    assert _drive(modules, steps[:1])[0]["snapshot"]["state"] == "waiting"


# ---- no clock, no console text --------------------------------------------------


def test_model_reads_no_clock_and_sets_no_timer(modules):
    result = _run(modules, """
      const forbidden = () => { throw new Error("the model used the clock or a timer"); };
      const saved = [];
      for (const [owner, name] of [[Date, "now"], [performance, "now"], [globalThis, "setTimeout"],
          [globalThis, "setInterval"], [globalThis, "requestAnimationFrame"]]) {
        saved.push([owner, name, owner[name]]);
        owner[name] = forbidden;
      }
      const RealDate = globalThis.Date;
      globalThis.Date = function () { throw new Error("the model made a Date"); };
      Object.assign(globalThis.Date, RealDate);
      try {
        const test = model.createSelfTest();
        test.opened(10);
        test.feed(arg.block, 20);
        test.tick(30);
        test.skip();
        test.rerun(40);
        test.readerLost(50);
        test.nextDeadline();
        return { state: test.snapshot().state };
      } catch (error) {
        return { error: String(error) };
      } finally {
        globalThis.Date = RealDate;
        for (const [owner, name, original] of saved) owner[name] = original;
      }""", {"block": _block()})
    assert result == {"state": "not_reported"}


MARKER = "MARKER-HOSTILE-4417"


def _words_only(value, allowed):
    """Every string in a snapshot is one of the allowed fixed words."""
    if isinstance(value, dict):
        for key, inner in value.items():
            assert key in allowed
            _words_only(inner, allowed)
    elif isinstance(value, list):
        for inner in value:
            _words_only(inner, allowed)
    elif isinstance(value, str):
        assert value in allowed
    else:
        assert value is None or isinstance(value, (int, bool))


def test_model_snapshot_holds_only_fixed_words_and_bounded_numbers(modules):
    allowed = SNAPSHOT_WORDS | SNAPSHOT_KEYS | {"verdict", "count", "best", "millivolts", "check",
                                                "reason", "wifi", "battery", "display"}
    hostile = [
        PREFIX + " wifi ok n=1 best=-5 " + MARKER + "\n",
        PREFIX + " display fail why=" + MARKER + "\n",
        PREFIX + " <script>" + MARKER + "</script>\n",
        MARKER + "\n", MARKER[:8],
    ]
    for case in (CASES[0], CASES[9], CASES[11]):
        text = "".join(line + "\n" for line in case["lines"])
        steps = [["feed", chunk, index] for index, chunk in enumerate(hostile)]
        steps += [["feed", text, 50], ["lost", 60]]
        for step in _drive(modules, steps):
            _words_only(step["snapshot"], allowed)
            assert MARKER not in json.dumps(step["snapshot"])
    for steps in (
        [["feed", hostile[0] + hostile[1], 0], ["lost", 1]],
        [["feed", hostile[2] + PREFIX + " start\n" + hostile[3], 0], ["gone", 1]],
        [["feed", PREFIX + " start\n" + hostile[4], 0], ["tick", 10**9]],
        [["feed", "SKYPANE-SELFTEST v2 start " + MARKER + "\n", 0]],
    ):
        for step in _drive(modules, steps):
            assert MARKER not in json.dumps(step["snapshot"])


def test_model_numbers_in_the_snapshot_stay_inside_the_firmwares_bounds(modules):
    text = PREFIX + " start\n" + PREFIX + " wifi ok n=999 best=-127\n" + (
        PREFIX + " battery ok mv=99999\n" + PREFIX + " display ok\n" + PREFIX + " end\n")
    checks = _last(modules, [["feed", text, 0]])["checks"]
    assert checks["wifi"] == {"verdict": "ok", "count": 999, "best": -127}
    assert checks["battery"]["millivolts"] == 99999
    overflow = text.replace("n=999", "n=1000").replace("mv=99999", "mv=100000")
    assert _last(modules, [["feed", overflow, 0]])["state"] == "running"


def test_model_ignores_a_time_that_is_not_a_number(modules):
    steps = [["opened", 0], ["feed", _block(), None], ["tick", "soon"], ["feed", _block(), "5"]]
    assert _last(modules, steps)["state"] == "waiting"
    assert _last(modules, steps[:1] + [["feed", _block(), 5]])["state"] == "passed"


def test_model_each_call_returns_a_fresh_snapshot_that_cannot_change_the_model(modules):
    result = _run(modules, """
      const test = model.createSelfTest();
      test.feed(arg, 0);
      const snapshot = test.snapshot();
      snapshot.state = "passed";
      snapshot.checks.display.verdict = "ok";
      snapshot.failedChecks.length = 0;
      snapshot.confirmed.push("wifi");
      const again = test.snapshot();
      return { state: again.state, failed: again.failedChecks.length,
               confirmed: again.confirmed.length, display: again.checks.display.verdict };""",
                  _block(display="busy"))
    assert result == {"state": "failed", "failed": 1, "confirmed": 0, "display": "failed"}
