# SPDX-License-Identifier: AGPL-3.0-only
"""The behaviour-over-source rule for every test root outside `companion/`.

A test asserts what the code does, never what its source text says. This
module finds the places where a test module outside `companion/` reads a
production source file (`.py`, `.js`, `.css`, `.html`, `.c`, `.h`) or any
planning-notes file as data, or reads source through `inspect`/`linecache`/
`tokenize` or a `__doc__` attribute. `companion/test_suite_guards.py` runs
it over every test module of those roots and fails on any read that
`SOURCE_READ_ALLOWLIST` does not name. (Companion tests keep their own,
stricter rules in that guard module.)

A read is flagged when the path it opens is built from a repository anchor
(`__file__`, or an upper-case module constant such as `REPO_ROOT`) and a
source-suffixed literal, or from a repo-relative source literal, or from a
`.planning` literal - directly or through names assigned from such a path.
Paths built from `tmp_path` or other lower-case fixtures are scratch files
a test wrote itself and are never flagged. Taking `.parent` or `dirname()`
of a source path yields a directory, so the source taint stops there.
"""

import ast
import collections
import os

SourceRead = collections.namedtuple("SourceRead", ["lineno", "scope", "detail"])

SOURCE_SUFFIXES = (".py", ".js", ".css", ".html", ".htm", ".c", ".h")

# Every test root pytest collects outside `companion/`, plus the roots that
# hold no test module today, so a test added there is scanned from day one.
SCANNED_ROOTS = (
    "server", "stub-server", "test-support", "deploy", "hardware", "scripts",
    "adsb-test", "firmware")

_SKIPPED_DIRS = frozenset({"__pycache__", "node_modules", "build", "managed_components"})

_READ_METHODS = frozenset({"read_text", "read_bytes", "open"})
_INSPECT_SOURCE_READERS = frozenset({
    "getsource", "getsourcelines", "getsourcefile", "getfile", "getcomments",
    "getdoc", "findsource"})
_SCRATCH_PREFIXES = ("tmp", "scratch")


def scanned_test_files(repo_root):
    """Every `test_*.py` and `conftest.py` under `SCANNED_ROOTS`, plus the
    repository's root `conftest.py`, as repo-relative paths."""
    found = {"conftest.py"} if os.path.isfile(os.path.join(repo_root, "conftest.py")) else set()
    for root in SCANNED_ROOTS:
        for dirpath, dirnames, filenames in os.walk(os.path.join(repo_root, root)):
            dirnames[:] = [d for d in dirnames if d not in _SKIPPED_DIRS and not d.startswith(".")]
            for name in filenames:
                if name.endswith(".py") and (name.startswith("test_") or name == "conftest.py"):
                    found.add(os.path.relpath(os.path.join(dirpath, name), repo_root))
    return sorted(found)


def _is_source_literal(value):
    return isinstance(value, str) and not value.startswith(("/", "http")) and \
        value.endswith(SOURCE_SUFFIXES)


def _is_planning_literal(value):
    return isinstance(value, str) and ".planning" in value and not value.startswith("http")


def _is_directory_of(node):
    """`x.parent`, `x.parents[...]` or `os.path.dirname(x)`: a directory,
    which is not itself a source file."""
    if isinstance(node, ast.Attribute) and node.attr in ("parent", "parents"):
        return True
    func = node.func if isinstance(node, ast.Call) else None
    return isinstance(func, (ast.Attribute, ast.Name)) and \
        getattr(func, "attr", getattr(func, "id", None)) == "dirname"


# Calls that build a path (or a collection of names) from their arguments,
# so a source name or anchor inside them still names the result. Any other
# call returns a new value, and the guard does not look inside it.
_PATH_BUILDERS = frozenset({
    "join", "Path", "PurePath", "str", "fspath", "abspath", "realpath", "normpath",
    "resolve", "absolute", "joinpath", "with_name", "with_suffix", "sorted", "list",
    "tuple", "set", "items", "keys", "values"})


def _is_opaque_call(node):
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    return getattr(func, "attr", getattr(func, "id", None)) not in _PATH_BUILDERS


def _path_nodes(node, keep_directories=False):
    """Every node of a path expression, skipping opaque calls and, unless
    `keep_directories`, directory-of subtrees."""
    todo = [node]
    while todo:
        current = todo.pop()
        if current is not node and (_is_opaque_call(current) or (
                not keep_directories and _is_directory_of(current))):
            continue
        yield current
        todo.extend(ast.iter_child_nodes(current))


def _is_anchor(name):
    return name == "__file__" or (name.lstrip("_")[:1].isupper() and name.upper() == name)


def _holds_source_name(node, tainted):
    """True when `node` holds a source file name (a literal, or a name
    bound to one), wherever it may later be opened."""
    return any(
        (isinstance(sub, ast.Constant) and _is_source_literal(sub.value)) or
        (isinstance(sub, ast.Name) and sub.id in tainted.names)
        for sub in _path_nodes(node))


def _is_source_path(node, tainted):
    """True when `node` builds the path of a repository source file."""
    names = {sub.id for sub in _path_nodes(node, keep_directories=True) if isinstance(sub, ast.Name)}
    if any(n.startswith(_SCRATCH_PREFIXES) for n in names):
        return False
    nodes = list(_path_nodes(node))
    literals = [sub.value for sub in nodes if isinstance(sub, ast.Constant)]
    if any(_is_planning_literal(v) for v in literals):
        return True
    if any(isinstance(sub, ast.Name) and sub.id in tainted.paths for sub in nodes):
        return True
    if any(_is_source_literal(v) and "/" in v for v in literals):
        return True
    return any(_is_anchor(n) for n in names) and _holds_source_name(node, tainted)


def _scope_nodes(scope):
    """The nodes of one scope, not descending into nested defs or classes."""
    todo = list(ast.iter_child_nodes(scope))
    while todo:
        node = todo.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            todo.extend(ast.iter_child_nodes(node))


def _bound_names(target):
    return {sub.id for sub in ast.walk(target) if isinstance(sub, ast.Name)}


Taint = collections.namedtuple("Taint", ["paths", "names"])


def _bind(node, value, tainted):
    """Add the names `node` binds to the taint sets `value` puts them in."""
    target = node.targets if isinstance(node, ast.Assign) else [node.target]
    bound = set().union(*(_bound_names(t) for t in target))
    if _is_source_path(value, tainted):
        tainted.paths.update(bound)
    elif _holds_source_name(value, tainted):
        tainted.names.update(bound)


def _tainted_names(scope, seed):
    """Names in `scope` bound (directly or transitively) to a source path,
    or to a source file name."""
    tainted = Taint(set(seed.paths), set(seed.names))
    while True:
        before = len(tainted.paths) + len(tainted.names)
        for node in _scope_nodes(scope):
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                _bind(node, node.value, tainted)
            elif isinstance(node, (ast.For, ast.comprehension)):
                _bind(node, node.iter, tainted)
        if len(tainted.paths) + len(tainted.names) == before:
            return tainted


def _is_write_mode(call):
    mode = call.args[1].value if len(call.args) >= 2 and isinstance(call.args[1], ast.Constant) else None
    for kw in call.keywords:
        if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
            mode = kw.value.value
    return isinstance(mode, str) and any(c in mode for c in "wax")


def _read_target(call):
    """The path expression a read call opens, or None when it is no read."""
    func = call.func
    if isinstance(func, ast.Name) and func.id == "open" or (
            isinstance(func, ast.Attribute) and func.attr == "open" and
            isinstance(func.value, ast.Name) and func.value.id in ("io", "codecs", "tokenize")):
        return call.args[0] if call.args and not _is_write_mode(call) else None
    if isinstance(func, ast.Attribute) and func.attr in _READ_METHODS:
        return None if func.attr == "open" and _is_write_mode(call) else func.value
    return None


def _introspection(node):
    """A description of a source read through introspection, or None."""
    if isinstance(node, ast.Attribute):
        if node.attr == "__doc__":
            return "...__doc__"
        if isinstance(node.value, ast.Name):
            module = node.value.id
            if module == "linecache" or (module == "inspect" and node.attr in _INSPECT_SOURCE_READERS):
                return "%s.%s" % (module, node.attr)
    return None


def _scopes(tree):
    """(scope name, scope node) for the module and every def in it, named
    `function` or `Class.method` after the top-level definition holding it."""
    yield "<module>", tree
    for top in tree.body:
        if isinstance(top, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for node in ast.walk(top):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield top.name, node
        elif isinstance(top, ast.ClassDef):
            for item in top.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for node in ast.walk(item):
                        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            yield "%s.%s" % (top.name, item.name), node


def find_source_reads(source, filename):
    """Every `SourceRead` in a test module's text, each tagged with the
    top-level function (or `Class.method`, or `<module>`) holding it."""
    tree = ast.parse(source, filename=filename)
    module_taint = _tainted_names(tree, Taint(set(), set()))
    found = []
    for scope_name, scope in _scopes(tree):
        tainted = module_taint if scope is tree else _tainted_names(scope, module_taint)
        for node in _scope_nodes(scope):
            detail = _introspection(node)
            if detail is None and isinstance(node, ast.Call):
                target = _read_target(node)
                if target is not None and _is_source_path(target, tainted):
                    detail = "reads %s" % ast.unparse(target)
            if detail is not None:
                found.append(SourceRead(node.lineno, scope_name, detail))
    return found


def unlisted_source_reads(source, filename, allowlist):
    """The `SourceRead`s of `filename` whose scope `allowlist` does not name."""
    return [read for read in find_source_reads(source, filename)
            if (filename, read.scope) not in allowlist]


_AGREEMENT = "C constant agreement: the firmware and the server must use the same value"
_GENERATED = "generated-artefact check: the committed file must equal the generator's output"
_VENDORED = "vendored-file pin: the committed bytes must stay upstream's"

# (test module, top-level function or Class.method, or <module>) -> why
# that scope may read a source file as data. Each entry must still hold a
# read (the guard's stale-entry test fails otherwise).
SOURCE_READ_ALLOWLIST = {
    ("server/test_diag_firmware_agreement.py", "<module>"): _AGREEMENT + " (diag field limits and token tables)",
    ("server/test_fault_screen_mask.py", "test_fault_screen_mask_header_matches_generator_output"): _GENERATED,
    ("server/test_fault_screen_mask.py", "test_no_connection_header_matches_generator_for_each_panel"): _GENERATED,
    ("server/test_updating_screen_mask.py", "test_updating_screen_mask_header_matches_generator_output"): _GENERATED,
    ("server/test_updating_screen_mask.py", "test_updating_header_matches_generator_for_each_panel"): _GENERATED,
    ("server/test_welcome_screen_mask.py", "test_the_firmware_moves_and_frames_the_back_where_the_server_does"): (
        _AGREEMENT + " (welcome-screen geometry #defines per panel)"),
    ("server/test_wake_stats_firmware_agreement.py", "test_cap_matches_the_firmware_constant"): (
        _AGREEMENT + " (FP_WAKE_STATS_MAX_LEN)"),
    ("stub-server/test_wizard_fast.py", "test_the_firmware_accepts_the_fast_sleep"): (
        _AGREEMENT + " (FP_SLEEP_S_MIN bounds the fast sleep the server hands out)"),
    ("server/test_label_qr.py", "test_pinned_bytes"): _VENDORED + " (server/vendor/qrcodegen.py)",
    ("server/test_setup_screen_agreement.py", "test_vendored_qrcodegen_is_byte_for_byte_upstream"): (
        _VENDORED + " (firmware/main/qrcodegen.[ch])"),
}
