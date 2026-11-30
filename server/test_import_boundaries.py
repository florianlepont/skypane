#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Guards that server/poll_loop.py is only an entrypoint, and that the
companion and the poll-cycle library depend on it in no direction:

  * importing companion.app never loads server.poll_loop
  * importing server.poll_cycle never loads server.poll_loop
  * server.poll_loop.run_once/PollBusy are the identical poll_cycle
    objects (the bindings main() needs), and poll_loop carries none of
    the transitional/removed names a caller might otherwise reach through
    it by habit
  * `python3 server/poll_loop.py --help` still works as the systemd
    entrypoint's own CLI, run from a cwd other than the repo root

Every subprocess check below proves this by importing fresh in a child
interpreter and inspecting sys.modules there, never by reading source
text - the same pattern companion/test_companion_app_03.py's own isolation
tests use.
"""
import json
import pkgutil
import subprocess
import sys

import pytest
from skypane_test_support import REPO_ROOT, child_env

import companion
import server.poll_cycle as poll_cycle
import server.poll_loop as poll_loop


def _run_child(script, cwd=None, timeout=60):
    return subprocess.run(
        [sys.executable, "-c", script], env=child_env(), cwd=cwd or REPO_ROOT,
        capture_output=True, text=True, timeout=timeout)


def test_companion_app_import_never_loads_poll_loop():
    """`import companion.app` in a fresh subprocess leaves server.poll_loop
    out of sys.modules - the companion reaches the poll cycle only through
    server.poll_cycle."""
    script = (
        "import json, sys\n"
        "import companion.app\n"
        "print(json.dumps('server.poll_loop' in sys.modules))\n"
    )
    result = _run_child(script)
    assert result.returncode == 0, result.stdout + result.stderr
    loaded = json.loads(result.stdout.strip().splitlines()[-1])
    assert loaded is False, (
        "expected importing companion.app to never pull in server.poll_loop, but it did")


def test_poll_cycle_import_never_loads_poll_loop():
    """`import server.poll_cycle` in a fresh subprocess leaves server.poll_loop
    out of sys.modules - poll_cycle never imports the entrypoint that wraps it."""
    script = (
        "import json, sys\n"
        "import server.poll_cycle\n"
        "print(json.dumps('server.poll_loop' in sys.modules))\n"
    )
    result = _run_child(script)
    assert result.returncode == 0, result.stdout + result.stderr
    loaded = json.loads(result.stdout.strip().splitlines()[-1])
    assert loaded is False, (
        "expected importing server.poll_cycle to never pull in server.poll_loop, but it did")


def test_poll_loop_run_once_is_the_poll_cycle_object():
    """server.poll_loop.run_once - the binding main() hands to the fleet
    loop - is the identical server.poll_cycle object, not a copy."""
    assert poll_loop.run_once is poll_cycle.run_once, (
        "expected poll_loop.run_once to be the identical poll_cycle.run_once object")


def test_poll_loop_carries_none_of_the_transitional_or_removed_names():
    """poll_loop has no now_s/poll_cycle_lock/_save_to_gallery/write_panel_atomic
    (this plan's own transitional bindings, now removed) and no load_poll_state
    (moved to state_store well before this plan) - a caller must reach every one
    of these through server.poll_cycle or server.state_store, never through
    server.poll_loop."""
    removed_names = (
        "now_s", "poll_cycle_lock", "_save_to_gallery", "write_panel_atomic",
        "load_poll_state",
    )
    for name in removed_names:
        assert not hasattr(poll_loop, name), (
            "poll_loop.%s still exists - should be reached only through "
            "server.poll_cycle or server.state_store" % name)


def test_poll_loop_help_works_from_another_cwd(tmp_path):
    """`python3 server/poll_loop.py --help` exits 0 and prints --state-dir,
    run with cwd set to a directory other than the repo root - proves the
    entrypoint's own repo-root sys.path bootstrap, not an accident of the
    caller's cwd."""
    script_path = "%s/server/poll_loop.py" % REPO_ROOT
    result = subprocess.run(
        [sys.executable, script_path, "--help"], env=child_env(), cwd=str(tmp_path),
        capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "--state-dir" in result.stdout, (
        "expected --help output to document --state-dir, got %r" % (result.stdout,))


def test_device_server_import_never_loads_detection():
    """Loading the device server by file path in a fresh interpreter leaves
    the detection module and the ADS-B provider code out of sys.modules: the
    pairing screens reach the render style module, which takes its label text
    from server.display_labels and not from the poll-side detection code."""
    script = (
        "import importlib.util, json, sys\n"
        "path = %r\n"
        "spec = importlib.util.spec_from_file_location('byos_under_test', path)\n"
        "module = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(module)\n"
        "print(json.dumps({name: name in sys.modules for name in\n"
        "    ('server.detection', 'server.plane.detect')}))\n"
    ) % (REPO_ROOT + "/stub-server/byos_server.py",)
    result = _run_child(script)
    assert result.returncode == 0, result.stdout + result.stderr
    loaded = json.loads(result.stdout.strip().splitlines()[-1])
    assert loaded == {"server.detection": False, "server.plane.detect": False}, (
        "loading the device server pulled in poll-side modules: %r" % (loaded,))


def _raise_import_error(name):
    raise ImportError("could not import package %s while listing modules" % name)


def _companion_production_modules():
    """Every non-test module of the companion package, found by walking the
    package, so a module added later is covered with no list to maintain."""
    names = []
    for info in pkgutil.walk_packages(
            companion.__path__, "companion.", onerror=_raise_import_error):
        last = info.name.rsplit(".", 1)[-1]
        if last.startswith("test_") or last == "conftest":
            continue
        names.append(info.name)
    return sorted(names)


@pytest.mark.parametrize("module", _companion_production_modules())
def test_every_companion_module_imports_first_in_a_fresh_interpreter(module):
    """Importing any one companion module alone, in a fresh interpreter,
    succeeds: no module depends on companion.layout having been imported
    before it."""
    result = _run_child("import %s\n" % module)
    assert result.returncode == 0, (
        "import %s alone failed:\n%s" % (module, result.stderr))


# Every module that sat in an import cycle once function-level imports were
# counted, as a strongly-connected-components scan over all imports lists
# them: the render dispatcher group, the airline registry group, the
# migration group and the companion shell group.
_CYCLE_MEMBER_MODULES = (
    "server.plane.render.layout",
    "server.plane.render.giant",
    "server.plane.render.giant.aircraft",
    "server.plane.render.giant.compose",
    "server.plane.render.giant.compose_c",
    "server.plane.render.giant.compose_landscape",
    "server.plane.render.giant.status",
    "server.plane.render.landscape",
    "server.plane.render.landscape_card",
    "server.plane.airline_default_types",
    "server.plane.airline_prefixes",
    "server.plane.enrich",
    "server.plane.illustrations",
    "server.plane.manual_resolutions",
    "server.plane.name_overrides",
    "server.plane.unresolved_prefixes",
    "server.fleet_db",
    "server.fleet_db_migrations",
    "server.history_db",
    "server.sqlite_migrations",
    "companion.console_fleet_view",
    "companion.pages.fleet_frames_list",
    "companion.preload_assets",
    "companion.ui_shell",
)


@pytest.mark.parametrize("module", _CYCLE_MEMBER_MODULES)
def test_every_module_of_the_former_lazy_cycles_imports_first(module):
    """Importing any module of the former lazy-import cycles alone, in a
    fresh interpreter, succeeds: no cut left a module-level import cycle
    that only works when another module of the group was imported first."""
    result = _run_child("import %s\n" % module)
    assert result.returncode == 0, (
        "import %s alone failed:\n%s" % (module, result.stderr))
