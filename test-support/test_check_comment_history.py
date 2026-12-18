# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for scripts/check_comment_history.py, the comment-history guard.

Loads the tool by file path (it is a standalone script, not a package) and
exercises its pattern matching, per-language extraction, same-code
comparison and CLI subcommands directly, plus one end-to-end `check` run
over a throwaway git repository with a planted history ID.
"""
import gzip
import importlib.util
import os
import subprocess
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL_PATH = os.path.join(REPO_ROOT, "scripts", "check_comment_history.py")


def _load_tool():
    spec = importlib.util.spec_from_file_location("check_comment_history", TOOL_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cch = _load_tool()


def _hits(text):
    """Return the list of (pattern_name, matched_text) found in a comment/docstring blob."""
    return [(name, matched) for name, _start, matched in cch.find_pattern_hits(text)]


def _hit_names(text):
    return {name for name, _matched in _hits(text)}


# ---------------------------------------------------------------------------
# Pattern positives, one per pattern x wrapped in each applicable comment
# syntax's literal delimiters (the delimiters themselves are irrelevant to
# find_pattern_hits, which operates on already-extracted comment text; the
# per-syntax extraction is proven separately below).
# ---------------------------------------------------------------------------

PLAN_ARTIFACT_SAMPLES = [
    "22-08-PLAN.md",
    "19-REVIEW.md",
    "06.6.3-CONTEXT",
    "12-04-SUMMARY.md",
    "07-02-RESEARCH",
    "14-01a-VERIFICATION.md",
    "09-03-UI-SPEC",
    "20-05-PATTERNS",
    "18-02-VALIDATION",
    "22-11-UAT",
]


@pytest.mark.parametrize("sample", PLAN_ARTIFACT_SAMPLES)
def test_plan_artifact_pattern_positive(sample):
    text = "# see %s for details" % sample
    assert "plan-artifact" in _hit_names(text), "did not flag %r" % sample


D_ID_SAMPLES = ["D-06", "D-A3", "D-34-03", "D-1", "D-123"]


@pytest.mark.parametrize("sample", D_ID_SAMPLES)
def test_d_id_pattern_positive(sample):
    text = "// decision %s applies here" % sample
    matched = [m for name, m in _hits(text) if name == "d-id"]
    assert sample in matched, "did not flag the full id %r, got %r" % (sample, matched)


ALLOWLISTED_PREFIXES = [
    "CFG", "TST", "FW", "INT", "CMP", "SEC", "DEVICE", "HYG", "EFF", "ARC",
    "RER", "PLANE", "DOC", "VIS", "MSG", "UXA", "UIR", "MR", "CP", "DP",
    "SEED", "UAT", "QT", "WR", "CR", "IN", "BL",
]


@pytest.mark.parametrize("prefix", ALLOWLISTED_PREFIXES)
def test_prefix_id_pattern_positive(prefix):
    text = "# requirement %s-14 covers this" % prefix
    assert "prefix-id" in _hit_names(text), "did not flag prefix %r" % prefix


THREAT_ID_SAMPLES = ["T-32-01", "T-32-01-01", "T-35-01"]


@pytest.mark.parametrize("sample", THREAT_ID_SAMPLES)
def test_threat_id_pattern_positive(sample):
    text = "/* threat %s mitigated below */" % sample
    assert "threat-id" in _hit_names(text), "did not flag %r" % sample


def test_quick_task_pattern_positive():
    text = "# fixed in quick task 260923-gaf"
    assert "quick-task" in _hit_names(text)


def test_phase_word_pattern_positive():
    text = "# left over from Phase 28"
    assert "phase-word" in _hit_names(text)


@pytest.mark.parametrize("text", [
    "untouched by this plan; migrated later",
    "a later phase must not be told",
    "This phase's own convention",
    "the schema-once guard from plan 03",
    "phase 16's parser",
])
def test_plan_phrase_pattern_positive(text):
    assert "plan-phrase" in _hit_names(text)


@pytest.mark.parametrize("text", [
    "the next fp_panel_guard_plan() call answers",
    "a flight plan and a floor plan",
    "the phase of the moon",
])
def test_plan_phrase_negative_not_flagged(text):
    assert "plan-phrase" not in _hit_names(text)


def test_doc_mode_skips_plan_phrase():
    assert cch.find_pattern_hits("an earlier plan of this log", doc=True) == []


def test_planning_path_pattern_positive():
    text = "# see .planning/audits/2026-09-23-code-audit.md"
    assert "planning-path" in _hit_names(text)


BARE_PLAN_ID_POSITIVES = [
    "# see plan 22-08 for the rationale",
    "# see Plan 22-08 for the rationale",
    "# 22-08 Task 3 covers this",
]


@pytest.mark.parametrize("text", BARE_PLAN_ID_POSITIVES)
def test_bare_plan_id_pattern_positive(text):
    assert "bare-plan-id" in _hit_names(text), "did not flag %r" % text


TIGHTENED_POSITIVES = [
    ("d-id", "# decision D-14c applies", "D-14c"),
    ("ui-spec-id", "# see 06.6.4.1.1-04 for the banner", "06.6.4.1.1-04"),
    ("threat-id", "# boundary guard, T-v26-01-01 discipline", "T-v26-01-01"),
    ("threat-id", "# hostile inputs (T-03.1-03-01)", "T-03.1-03-01"),
    ("threat-id", "# never read (T-kih-01)", "T-kih-01"),
    ("finding-id", "# revoked server-side (A-33)", "A-33"),
    ("finding-id", "# the next wake figure (S-02)", "S-02"),
    ("finding-id", "# closure of UF-16-05", "UF-16-05"),
    ("finding-id", "# SYNTHETIC (A-02-02-01)", "A-02-02-01"),
    ("bare-plan-id", "# 25-01's value-controls.js refuses", "25-01's"),
    ("bare-plan-id", "# since 22-05 the flag is absent", "22-05"),
    ("bare-plan-id", "# the pinned pre-06-10 digest", "pre-06-10"),
    ("bare-plan-id", "# element 23-03 shipped", "23-03"),
]


@pytest.mark.parametrize("name,text,matched", TIGHTENED_POSITIVES)
def test_tightened_pattern_positive(name, text, matched):
    assert (name, matched) in _hits(text), "did not flag %r in %r" % (matched, text)


TIGHTENED_NEGATIVES = [
    "# the 23:00-07:00 quiet window",
    "# between 02:00-03:00 local time",
    "# on 2026-09-01 the fixture starts",
    "# refresh takes ~12-30 s",
    "# the 30-60s band",
    "# 60-65 % of the viewport",
    "# (36-20)/2 = 8 centres the pill",
    "# runway_id='06-24' and runway 02-20 are Orly designators",
    "# see pages 10-20 of the datasheet",
    "# lines 12-30 are generated",
    "# the antenna part A-01",
]


@pytest.mark.parametrize("text", TIGHTENED_NEGATIVES)
def test_tightened_negative_not_flagged(text):
    code_hits = [h for h in _hits(text) if h[0] != "finding-id"]
    assert code_hits == [], "false positive on %r: %r" % (text, code_hits)


def test_doc_mode_skips_planning_path_and_finding_id():
    text = "see .planning/PROJECT.md and the antenna A-01 part"
    assert {n for n, _s, _m in cch.find_pattern_hits(text, doc=True)} == set()
    assert {n for n, _s, _m in cch.find_pattern_hits(text)} == {"planning-path", "finding-id"}


def test_doc_mode_allows_a_pointer_with_a_plan_file_name():
    text = "see `.planning/phases/01-x/01-05-SUMMARY.md` for the record"
    assert cch.find_pattern_hits(text, doc=True) == []
    assert cch.find_pattern_hits("see 01-05-SUMMARY.md here", doc=True) != []


def test_doc_mode_still_flags_history_ids():
    text = "decided in Phase 12 under D-07 (plan 12-03)"
    names = {n for n, _s, _m in cch.find_pattern_hits(text, doc=True)}
    assert {"phase-word", "d-id", "bare-plan-id"} <= names


def test_markdown_extraction_skips_fenced_blocks():
    source = "intro Phase 3\n```\nraw log Phase 4\n```\noutro\n"
    spans = cch.extract_markdown(source)
    assert spans == [(1, "intro Phase 3"), (5, "outro")]


def test_check_scans_markdown_outside_planning(scratch_repo):
    _write(scratch_repo / "NOTES.md", "A note about Phase 12.\n")
    (scratch_repo / ".planning").mkdir()
    _write(scratch_repo / ".planning" / "STATE.md", "Phase 12 is current.\n")
    subprocess.run(["git", "add", "-A"], cwd=scratch_repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=scratch_repo, check=True)
    result = subprocess.run(
        [sys.executable, TOOL_PATH, "check"], cwd=scratch_repo, capture_output=True, text=True
    )
    assert result.returncode != 0
    assert "NOTES.md" in result.stdout
    assert ".planning/STATE.md" not in result.stdout


# ---------------------------------------------------------------------------
# Negatives: legitimate technical text that must never be flagged, and IDs
# that only appear where the guard must not look (string literals, JS
# URLs/regex literals, CSS url(), Python f-strings).
# ---------------------------------------------------------------------------

NEGATIVE_TEXTS = [
    "# hashed with SHA-256",
    "# encoded as UTF-8",
    "# see VPS-1 for the host",
    "# served over HTTP-2",
    "# generated on 2026-09-23",
    "# vendored as runway-02-20.png",
    "# see pages 10-20 of the datasheet",
    "# happens once in a blue moon, like the phase of the moon",
    "# retry after phase 2 completes",
]


@pytest.mark.parametrize("text", NEGATIVE_TEXTS)
def test_negative_text_not_flagged(text):
    assert _hits(text) == [], "false positive on %r: %r" % (text, _hits(text))


def test_id_inside_python_string_literal_not_flagged():
    source = 'x = "see 22-08-PLAN.md for details"  # unrelated comment\n'
    spans = cch.extract_python(source)
    combined = "\n".join(text for _line, text in spans)
    assert "plan-artifact" not in _hit_names(combined)


def test_id_inside_python_fstring_not_flagged():
    source = 'msg = f"decision D-06 applies"  # nothing to see here\n'
    spans = cch.extract_python(source)
    combined = "\n".join(text for _line, text in spans)
    assert "d-id" not in _hit_names(combined)


def test_id_inside_js_url_not_flagged():
    source = 'const u = "https://example.org/22-08-PLAN.md"; // fetch it\n'
    spans = cch.extract_js(source)
    combined = "\n".join(text for _line, text in spans)
    assert "plan-artifact" not in _hit_names(combined)


def test_id_inside_js_regex_literal_not_flagged():
    source = "const re = /D-06/; // matches a decision id\n"
    spans = cch.extract_js(source)
    combined = "\n".join(text for _line, text in spans)
    assert "d-id" not in _hit_names(combined)


def test_id_inside_css_url_not_flagged():
    source = "body { background: url(22-08-PLAN.md); } /* background image */\n"
    spans = cch.extract_css(source)
    combined = "\n".join(text for _line, text in spans)
    assert "plan-artifact" not in _hit_names(combined)


# ---------------------------------------------------------------------------
# Per-syntax extraction: the plan-artifact and d-id patterns each planted in
# every comment syntax that can carry it.
# ---------------------------------------------------------------------------

def test_python_hash_comment_extraction_flags_id():
    source = "x = 1  # see 22-08-PLAN.md\n"
    spans = cch.extract_python(source)
    combined = "\n".join(text for _line, text in spans)
    assert "plan-artifact" in _hit_names(combined)


def test_python_docstring_extraction_flags_id():
    source = '''def f():\n    """Does a thing (D-06)."""\n    return 1\n'''
    spans = cch.extract_python(source)
    combined = "\n".join(text for _line, text in spans)
    assert "d-id" in _hit_names(combined)


def test_c_line_comment_extraction_flags_id():
    source = 'int x = 1; // see 22-08-PLAN.md\n'
    spans = cch.extract_c(source)
    combined = "\n".join(text for _line, text in spans)
    assert "plan-artifact" in _hit_names(combined)


def test_c_block_comment_extraction_flags_id():
    source = '/* decision D-06 applies */\nint x = 1;\n'
    spans = cch.extract_c(source)
    combined = "\n".join(text for _line, text in spans)
    assert "d-id" in _hit_names(combined)


def test_js_line_comment_extraction_flags_id():
    source = 'let x = 1; // see 22-08-PLAN.md\n'
    spans = cch.extract_js(source)
    combined = "\n".join(text for _line, text in spans)
    assert "plan-artifact" in _hit_names(combined)


def test_js_block_comment_extraction_flags_id():
    source = '/* decision D-06 applies */\nlet x = 1;\n'
    spans = cch.extract_js(source)
    combined = "\n".join(text for _line, text in spans)
    assert "d-id" in _hit_names(combined)


def test_css_block_comment_extraction_flags_id():
    source = '/* see 22-08-PLAN.md */\nbody { color: red; }\n'
    spans = cch.extract_css(source)
    combined = "\n".join(text for _line, text in spans)
    assert "plan-artifact" in _hit_names(combined)


def test_hash_format_extraction_flags_id():
    source = "#!/bin/sh\n# decision D-06 applies\necho hi\n"
    spans = cch.extract_hash(source, "example.sh")
    combined = "\n".join(text for _line, text in spans)
    assert "d-id" in _hit_names(combined)


def test_hash_format_ignores_hash_inside_quotes():
    source = 'echo "no # comment here"\n'
    spans = cch.extract_hash(source, "example.sh")
    assert spans == []


def test_xml_comment_extraction_flags_id():
    source = "<plist>\n<!-- see 22-08-PLAN.md -->\n</plist>\n"
    spans = cch.extract_xml(source)
    combined = "\n".join(text for _line, text in spans)
    assert "plan-artifact" in _hit_names(combined)


# ---------------------------------------------------------------------------
# same-code
# ---------------------------------------------------------------------------

def _write(path, content):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)


@pytest.fixture
def scratch_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    return repo


def _commit_all(repo, message):
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=repo, check=True)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def test_same_code_python_equal_for_comment_only_edit(scratch_repo):
    _write(scratch_repo / "m.py", "def f():\n    # 22-08-PLAN.md note\n    return 1\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.py", "def f():\n    # trimmed note\n    return 1\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.py"])
    assert differing == []


def test_same_code_python_differs_for_code_token_change(scratch_repo):
    _write(scratch_repo / "m.py", "def f():\n    return 1\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.py", "def f():\n    return 2\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.py"])
    assert differing != []


def test_same_code_python_differs_for_dropped_pragma(scratch_repo):
    _write(scratch_repo / "m.py", "import os  # noqa: F401\nx = 1\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.py", "import os\nx = 1\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.py"])
    assert differing != []


def test_same_code_python_differs_for_changed_spdx_line(scratch_repo):
    _write(scratch_repo / "m.py", "# SPDX-License-Identifier: Apache-2.0\nx = 1\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.py", "# SPDX-License-Identifier: MIT\nx = 1\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.py"])
    assert differing != []


def test_same_code_python_keeps_module_docstring_when_dunder_doc_read(scratch_repo):
    _write(
        scratch_repo / "m.py",
        '"""Old help text."""\nimport argparse\nargparse.ArgumentParser(description=__doc__)\n',
    )
    base = _commit_all(scratch_repo, "base")
    _write(
        scratch_repo / "m.py",
        '"""New help text."""\nimport argparse\nargparse.ArgumentParser(description=__doc__)\n',
    )
    differing = cch.same_code(str(scratch_repo), base, paths=["m.py"])
    assert differing != [], "a changed module docstring must count as code when __doc__ is read"


def test_same_code_python_ignores_docstring_when_dunder_doc_only_in_a_string_literal(scratch_repo):
    """A string literal that merely spells `__doc__` (e.g. test fixture data
    for a static-analysis guard) must not be mistaken for the module reading
    its own docstring -- the AST check looks for a real `ast.Name` load, not
    a text substring."""
    _write(scratch_repo / "m.py", '"""Old help text."""\nX = "__doc__"\n')
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.py", '"""New help text."""\nX = "__doc__"\n')
    differing = cch.same_code(str(scratch_repo), base, paths=["m.py"])
    assert differing == [], "a __doc__ substring inside a string literal must not pin the docstring"


def test_same_code_python_ignores_docstring_when_dunder_doc_is_attribute_access(scratch_repo):
    """`other_module.__doc__` reads someone else's docstring, not this
    module's own -- must not trigger the keep-module-doc heuristic."""
    _write(scratch_repo / "m.py", '"""Old help text."""\nimport sys\nX = sys.__doc__\n')
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.py", '"""New help text."""\nimport sys\nX = sys.__doc__\n')
    differing = cch.same_code(str(scratch_repo), base, paths=["m.py"])
    assert differing == [], "an attribute access to another object's __doc__ must not pin the docstring"


def test_same_code_allow_suppresses_a_listed_file(scratch_repo):
    _write(scratch_repo / "m.py", "def f():\n    return 1\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.py", "def f():\n    return 2\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.py"], allow=["m.py"])
    assert differing == []


def test_same_code_cli_allow_takes_one_path_and_keeps_positional_paths(scratch_repo, monkeypatch):
    _write(scratch_repo / "a.py", "x = 1\n")
    _write(scratch_repo / "b.py", "y = 1\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "a.py", "x = 2\n")
    _write(scratch_repo / "b.py", "y = 2\n")
    monkeypatch.chdir(scratch_repo)
    assert cch.main(["same-code", "--base", base, "--allow", "a.py", "b.py"]) == 1
    assert cch.main(["same-code", "--base", base, "--allow", "a.py", "--allow", "b.py", "a.py", "b.py"]) == 0


def test_same_code_hash_allows_a_comment_to_shrink(scratch_repo):
    _write(scratch_repo / "run.sh", "#!/bin/sh\n# one\n# two\n# three\necho hi\n\necho bye\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "run.sh", "#!/bin/sh\n# one line now\necho hi\necho bye\n")
    assert cch.same_code(str(scratch_repo), base, paths=["run.sh"]) == []


def test_same_code_hash_still_catches_a_changed_directive(scratch_repo):
    _write(scratch_repo / "u.service", "[Service]\n# why\nUser=skypane\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "u.service", "[Service]\nUser=root\n")
    assert cch.same_code(str(scratch_repo), base, paths=["u.service"]) != []


def test_same_code_sdkconfig_keeps_disabled_symbol_lines(scratch_repo):
    _write(scratch_repo / "sdkconfig.defaults", "# note\n# CONFIG_FOO is not set\nCONFIG_BAR=y\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "sdkconfig.defaults", "CONFIG_BAR=y\n")
    assert cch.same_code(str(scratch_repo), base, paths=["sdkconfig.defaults"]) != []


def test_same_code_xml_compares_markup_without_comments(scratch_repo):
    _write(scratch_repo / "a.plist.template", "<plist>\n<!-- long\nnote -->\n<key>K</key>\n</plist>\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "a.plist.template", "<plist>\n<!-- short -->\n<key>K</key>\n</plist>\n")
    assert cch.same_code(str(scratch_repo), base, paths=["a.plist.template"]) == []
    _write(scratch_repo / "a.plist.template", "<plist>\n<key>J</key>\n</plist>\n")
    assert cch.same_code(str(scratch_repo), base, paths=["a.plist.template"]) != []


def test_same_code_c_equal_for_comment_only_edit(scratch_repo):
    _write(scratch_repo / "m.c", "int f(void) {\n    // 22-08-PLAN.md note\n    return 1;\n}\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.c", "int f(void) {\n    // trimmed note\n    return 1;\n}\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.c"])
    assert differing == []


def test_same_code_c_differs_for_code_token_change(scratch_repo):
    _write(scratch_repo / "m.c", "int f(void) {\n    return 1;\n}\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.c", "int f(void) {\n    return 2;\n}\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.c"])
    assert differing != []


def test_same_code_js_equal_for_comment_only_edit(scratch_repo):
    _write(scratch_repo / "m.js", "function f() {\n  // 22-08-PLAN.md note\n  return 1;\n}\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.js", "function f() {\n  // trimmed note\n  return 1;\n}\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.js"])
    assert differing == []


def test_same_code_js_differs_for_code_token_change(scratch_repo):
    _write(scratch_repo / "m.js", "function f() {\n  return 1;\n}\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.js", "function f() {\n  return 2;\n}\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.js"])
    assert differing != []


def test_same_code_css_equal_for_comment_only_edit(scratch_repo):
    _write(scratch_repo / "m.css", "/* 22-08-PLAN.md note */\nbody { color: red; }\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.css", "/* trimmed note */\nbody { color: red; }\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.css"])
    assert differing == []


def test_same_code_css_differs_for_code_token_change(scratch_repo):
    _write(scratch_repo / "m.css", "body { color: red; }\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.css", "body { color: blue; }\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.css"])
    assert differing != []


def test_same_code_hash_format_equal_for_comment_only_edit(scratch_repo):
    _write(scratch_repo / "m.sh", "#!/bin/sh\n# 22-08-PLAN.md note\necho hi\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.sh", "#!/bin/sh\n# trimmed note\necho hi\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.sh"])
    assert differing == []


def test_same_code_hash_format_differs_for_code_line_change(scratch_repo):
    _write(scratch_repo / "m.sh", "#!/bin/sh\necho hi\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.sh", "#!/bin/sh\necho bye\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.sh"])
    assert differing != []


def test_same_code_sdkconfig_removed_config_line_differs(scratch_repo):
    _write(scratch_repo / "sdkconfig.defaults", "# a comment\nCONFIG_FOO=y\n# CONFIG_BAR is not set\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "sdkconfig.defaults", "# a comment\nCONFIG_FOO=y\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["sdkconfig.defaults"])
    assert differing != [], "dropping a sdkconfig CONFIG_ line must count as a code change"


def test_same_code_pragma_multiset_change_alone_differs_for_hash_format(scratch_repo):
    _write(scratch_repo / "m.sh", "#!/bin/sh\n# shellcheck disable=SC2086\necho hi\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.sh", "#!/bin/sh\necho hi\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.sh"])
    assert differing != []


@pytest.mark.parametrize("directive", [
    "# shellcheck disable=SC2086",
    "# shellcheck enable=all",
    "# shellcheck source=./lib.sh",
    "# shellcheck shell=bash",
    "# shellcheck external-sources=true",
])
def test_pragma_multiset_matches_every_real_shellcheck_directive_shape(directive):
    assert sum(cch._pragma_spdx_multiset(directive).values()) == 1


def test_pragma_multiset_ignores_shellcheck_prose_that_is_not_a_directive():
    """A sentence that merely starts with the word "shellcheck" (describing
    the tool, not invoking a directive) must not be treated as a pragma --
    it is free to be edited like any other comment."""
    prose = "# shellcheck is preinstalled on the ubuntu-24.04 runner image"
    assert dict(cch._pragma_spdx_multiset(prose)) == {}


def test_same_code_shellcheck_prose_comment_may_be_reworded(scratch_repo):
    _write(scratch_repo / "m.sh", "#!/bin/sh\n# shellcheck is preinstalled here\necho hi\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.sh", "#!/bin/sh\n# shellcheck ships with the runner\necho hi\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.sh"])
    assert differing == [], "prose starting with 'shellcheck' is not a pragma and may be reworded"


def test_same_code_real_shellcheck_directive_must_stay_byte_identical(scratch_repo):
    _write(scratch_repo / "m.sh", "#!/bin/sh\n# shellcheck disable=SC2086\necho hi\n")
    base = _commit_all(scratch_repo, "base")
    _write(scratch_repo / "m.sh", "#!/bin/sh\n# shellcheck disable=SC2154\necho hi\n")
    differing = cch.same_code(str(scratch_repo), base, paths=["m.sh"])
    assert differing != [], "changing a real shellcheck directive's value must still be flagged"


# ---------------------------------------------------------------------------
# ratio
# ---------------------------------------------------------------------------

def test_ratio_tsv_columns_and_values(tmp_path):
    f = tmp_path / "m.py"
    _write(f, "x = 1  # 22-08-PLAN.md\ny = 2\n")
    out = tmp_path / "ratio.tsv"
    cch.write_ratio_tsv([str(f)], str(out), root=str(tmp_path))
    lines = out.read_text().splitlines()
    header = lines[0].split("\t")
    assert header == ["path", "lines", "comment_lines", "ratio", "history_hits", "bytes", "gzip_bytes"]
    row = lines[1].split("\t")
    assert row[0] == "m.py"
    assert int(row[1]) == 2
    assert int(row[2]) == 1
    assert int(row[4]) == 1
    assert int(row[5]) == f.stat().st_size
    assert int(row[6]) == len(gzip.compress(f.read_bytes(), 9))


def test_ratio_markdown_before_after_table(tmp_path):
    f = tmp_path / "m.py"
    _write(f, "x = 1  # 22-08-PLAN.md\ny = 2\n")
    before = tmp_path / "before.tsv"
    cch.write_ratio_tsv([str(f)], str(before), root=str(tmp_path))
    _write(f, "x = 1\ny = 2\n")
    md = cch.markdown_ratio_table([str(f)], str(before), root=str(tmp_path))
    assert "m.py" in md
    assert "|" in md


# ---------------------------------------------------------------------------
# check: end-to-end over a throwaway git repository with a planted ID
# ---------------------------------------------------------------------------

def test_check_flags_planted_id_in_temp_git_repo(scratch_repo):
    _write(scratch_repo / "clean.py", "x = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=scratch_repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=scratch_repo, check=True)
    result = subprocess.run(
        [sys.executable, TOOL_PATH, "check", "--paths", "clean.py"],
        cwd=scratch_repo,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    _write(scratch_repo / "clean.py", "x = 1  # see D-06\n")
    result = subprocess.run(
        [sys.executable, TOOL_PATH, "check", "--paths", "clean.py"],
        cwd=scratch_repo,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "clean.py" in result.stdout


def test_check_no_args_scans_every_tracked_file(scratch_repo):
    """`check` with no `--paths` scans every tracked code file, with no
    exceptions list to skip past (the pending mechanism was removed once
    every group had been purged)."""
    _write(scratch_repo / "any.py", "x = 1  # see D-06\n")
    subprocess.run(["git", "add", "-A"], cwd=scratch_repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=scratch_repo, check=True)
    result = subprocess.run(
        [sys.executable, TOOL_PATH, "check"],
        cwd=scratch_repo,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0, "check with no args must scan every tracked file"
    assert "any.py" in result.stdout


def test_tool_own_comments_pass_check():
    result = subprocess.run(
        [sys.executable, TOOL_PATH, "check", "--paths", "scripts/check_comment_history.py"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_test_file_itself_passes_check():
    result = subprocess.run(
        [sys.executable, TOOL_PATH, "check", "--paths", "test-support/test_check_comment_history.py"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_runs_on_a_bare_stdlib_interpreter(scratch_repo):
    """The tool needs nothing beyond the standard library: `check` runs to
    a verdict under `-I -S`, which hides site-packages, so any third-party
    import (at load or inside the check path) would fail it."""
    _write(scratch_repo / "clean.py", "x = 1\n")
    _write(scratch_repo / "dirty.py", "x = 1  # see D-06\n")
    subprocess.run(["git", "add", "-A"], cwd=scratch_repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=scratch_repo, check=True)
    bare = [sys.executable, "-I", "-S", TOOL_PATH, "check", "--paths"]
    clean = subprocess.run(bare + ["clean.py"], cwd=scratch_repo, capture_output=True, text=True)
    assert clean.returncode == 0, clean.stdout + clean.stderr
    dirty = subprocess.run(bare + ["dirty.py"], cwd=scratch_repo, capture_output=True, text=True)
    assert dirty.returncode == 1, dirty.stdout + dirty.stderr
    assert "dirty.py" in dirty.stdout
