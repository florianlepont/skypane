# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour of the header scripts/measure_efficiency.py prints (no network).

Its output is pasted into public records, so the header must name the kind of
machine and never the machine itself.
"""
import argparse
import importlib.util
import pathlib
import platform
import socket

_PATH = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "measure_efficiency.py"
_SPEC = importlib.util.spec_from_file_location("measure_efficiency", _PATH)
measure = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(measure)

_SENTINEL = "sentinel-host-name-7c1e"


def _header(monkeypatch):
    monkeypatch.setattr(platform, "node", lambda: _SENTINEL)
    monkeypatch.setattr(socket, "gethostname", lambda: _SENTINEL)
    args = argparse.Namespace(label="before", repeats=3, latency="0")
    return measure.build_header(args)


def test_the_header_never_prints_the_host_name(monkeypatch):
    assert _SENTINEL not in _header(monkeypatch)


def test_the_machine_line_names_the_cpu_architecture(monkeypatch):
    lines = _header(monkeypatch).splitlines()
    machine = [line for line in lines if line.startswith("- Machine:")]
    assert machine == ["- Machine: %s" % platform.machine()]
