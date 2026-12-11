# SPDX-License-Identifier: AGPL-3.0-only
"""The server-level metrics store: what the poll adds to it, that
overlapping writers lose nothing, and that a fault of the store never
touches a poll cycle or a frame's own history.
"""
import multiprocessing
import os
import sqlite3
import sys
import threading

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import server.history_db as history_db  # noqa: E402
import server.metrics_store as metrics_store  # noqa: E402
import server.plane.enrich as enrich  # noqa: E402
import server.poll_cycle as poll_cycle  # noqa: E402

GEOFENCE_PATH = os.path.join(REPO_ROOT, "server", "data", "runway3.json")
CLOCK_BASE = 1_700_000_000.0
NOW = "2026-11-18T10:20:00+00:00"
HOUR = "2026-11-18T10:00:00+00:00"


def _rows(root, sql):
    conn = sqlite3.connect(metrics_store.metrics_db_path(root))
    try:
        return [tuple(r) for r in conn.execute(sql)]
    finally:
        conn.close()


def test_counters_add_up_per_hour_directory_and_outcome(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, NOW, [("vrs", "found"), ("adsbdb", "failed")])
    metrics_store.record_cycle(root, "2026-11-18T10:50:00+00:00", [("vrs", "found")])
    metrics_store.record_cycle(root, "2026-11-18T11:05:00+00:00", [("vrs", "none")])
    assert _rows(root, "SELECT hour, directory, outcome, n FROM route_requests ORDER BY 1,2,3") == [
        (HOUR, "adsbdb", "failed", 1), (HOUR, "vrs", "found", 2),
        ("2026-11-18T11:00:00+00:00", "vrs", "none", 1)]


def test_requests_outside_the_known_directories_and_outcomes_are_ignored(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, NOW, [("other", "found"), ("vrs", "weird"), "x", ("vrs", "found")])
    assert _rows(root, "SELECT directory, outcome, n FROM route_requests") == [("vrs", "found", 1)]


def test_the_last_answer_and_reachability_only_move_forward(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, "2026-11-18T10:20:00+00:00", [("vrs", "found")])
    metrics_store.record_cycle(root, "2026-11-18T10:30:00+00:00", [("vrs", "failed")])
    metrics_store.record_cycle(root, "2026-11-18T10:10:00+00:00", [("vrs", "found")])
    assert _rows(root, "SELECT directory, last_ts, last_outcome, last_answer_ts FROM directory_state") == [
        ("vrs", "2026-11-18T10:30:00+00:00", "failed", "2026-11-18T10:20:00+00:00")]


def test_identifications_count_source_directory_and_agreement(tmp_path):
    root = str(tmp_path)
    for corroborated in (True, True, False, None):
        metrics_store.record_cycle(root, NOW, identification={
            "route_source": "fresh_hit", "route_directory": "vrs", "corroborated": corroborated})
    metrics_store.record_cycle(root, NOW, identification={
        "route_source": "miss", "route_directory": None, "corroborated": True})
    assert _rows(root, "SELECT route_source, route_directory, corroborated, n FROM identifications ORDER BY 1,3") == [
        ("fresh_hit", "vrs", "False", 1), ("fresh_hit", "vrs", "None", 1), ("fresh_hit", "vrs", "True", 2),
        ("miss", "", "True", 1)]


def test_an_unresolved_prefix_is_counted_then_dropped_once_it_resolves(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, "2026-11-18T10:00:00+00:00", unresolved=("ZZZ", "zzz123"))
    metrics_store.record_cycle(root, "2026-11-18T10:05:00+00:00", unresolved=("ZZZ", "ZZZ9" * 10))
    assert _rows(root, "SELECT prefix, count, first_seen, last_seen, example_callsign FROM unresolved_prefixes") == [
        ("ZZZ", 2, "2026-11-18T10:00:00+00:00", "2026-11-18T10:05:00+00:00",
         ("ZZZ9" * 10)[:enrich.UNRESOLVED_EXAMPLE_MAX_LEN])]
    metrics_store.record_cycle(root, NOW, resolved_prefix="ZZZ")
    assert _rows(root, "SELECT * FROM unresolved_prefixes") == []


def test_the_unresolved_registry_keeps_its_entry_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(enrich, "UNRESOLVED_PREFIX_MAX_ENTRIES", 3)
    root = str(tmp_path)
    for index, prefix in enumerate(("AAA", "BBB", "CCC", "DDD")):
        metrics_store.record_cycle(root, "2026-11-18T10:0%d:00+00:00" % index, unresolved=(prefix, prefix))
    metrics_store.record_cycle(root, "2026-11-18T10:09:00+00:00", unresolved=("BBB", "BBB"))
    assert [r[0] for r in _rows(root, "SELECT prefix FROM unresolved_prefixes ORDER BY 1")] == ["BBB", "CCC", "DDD"]


def test_buckets_older_than_the_retention_are_pruned_once_a_day(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, "2026-09-01T10:00:00+00:00", [("vrs", "found")])
    metrics_store.record_cycle(root, "2026-11-18T10:00:00+00:00", [("vrs", "found")])
    assert [r[0] for r in _rows(root, "SELECT hour FROM route_requests")] == [HOUR[:11] + "10:00:00+00:00"]
    # A second write on the same day does not run the prune again.
    conn = sqlite3.connect(metrics_store.metrics_db_path(root))
    conn.execute("INSERT INTO route_requests VALUES ('2026-01-01T00:00:00+00:00', 'vrs', 'found', 1)")
    conn.commit()
    conn.close()
    metrics_store.record_cycle(root, "2026-11-18T12:00:00+00:00", [("vrs", "found")])
    assert len(_rows(root, "SELECT hour FROM route_requests")) == 3


def test_the_file_is_private_and_in_wal_mode(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, NOW, [("vrs", "found")])
    assert os.stat(metrics_store.metrics_db_path(root)).st_mode & 0o777 == 0o600
    assert _rows(root, "PRAGMA journal_mode") == [("wal",)]
    assert _rows(root, "PRAGMA user_version") == [(metrics_store.SCHEMA_VERSION,)]


def test_a_newer_schema_stamp_is_kept(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, NOW, [("vrs", "found")])
    conn = sqlite3.connect(metrics_store.metrics_db_path(root))
    conn.execute("PRAGMA user_version = 9")
    conn.close()
    metrics_store.record_cycle(root, NOW, [("vrs", "found")])
    assert _rows(root, "PRAGMA user_version") == [(9,)]
    assert _rows(root, "SELECT n FROM route_requests") == [(2,)]


def test_nothing_to_add_creates_no_file(tmp_path):
    metrics_store.record_cycle(str(tmp_path), NOW)
    metrics_store.record_cycle(str(tmp_path), "not a time", [("vrs", "found")])
    assert not os.path.exists(metrics_store.metrics_db_path(str(tmp_path)))


def test_threads_writing_the_same_bucket_lose_no_update(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, NOW, [("vrs", "found")])

    def work():
        for _ in range(15):
            metrics_store.record_cycle(root, NOW, [("vrs", "found")], unresolved=("ZZZ", "ZZZ1"))

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert _rows(root, "SELECT n FROM route_requests") == [(61,)]
    assert _rows(root, "SELECT count FROM unresolved_prefixes") == [(60,)]


def _process_work(root):
    for _ in range(15):
        metrics_store.record_cycle(root, NOW, [("vrs", "found")])


def test_processes_writing_the_same_bucket_lose_no_update(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, NOW, [("vrs", "found")])
    context = multiprocessing.get_context("spawn")
    processes = [context.Process(target=_process_work, args=(root,)) for _ in range(3)]
    for process in processes:
        process.start()
    for process in processes:
        process.join(60)
    assert [p.exitcode for p in processes] == [0, 0, 0]
    assert _rows(root, "SELECT n FROM route_requests") == [(46,)]


@pytest.mark.parametrize("breakage", ["corrupt", "unwritable_root", "locked", "disk_full"])
def test_a_fault_is_logged_and_never_raised(tmp_path, monkeypatch, capsys, breakage):
    root = str(tmp_path / "root")
    os.makedirs(root)
    if breakage == "corrupt":
        with open(metrics_store.metrics_db_path(root), "wb") as fh:
            fh.write(b"this is not a database" * 100)
    elif breakage == "unwritable_root":
        root = str(tmp_path / "file")
        open(root, "w").close()
    elif breakage == "locked":
        monkeypatch.setattr(metrics_store, "WRITE_BUSY_TIMEOUT_MS", 50)
        metrics_store.record_cycle(root, NOW, [("vrs", "found")])
        holder = sqlite3.connect(metrics_store.metrics_db_path(root), isolation_level=None)
        holder.execute("BEGIN IMMEDIATE")
    else:
        def full(*_args, **_kwargs):
            raise sqlite3.OperationalError("database or disk is full")
        monkeypatch.setattr(metrics_store, "_add_requests", full)
    metrics_store.record_cycle(root, NOW, [("vrs", "found")])
    out = capsys.readouterr().out
    assert out.count("poll_loop: metrics write failed") == 1


def _snapshot(hex_code, callsign):
    return {"ac": [{
        "hex": hex_code, "flight": callsign, "lat": 48.7233, "lon": 2.3794,
        "alt_baro": 450, "gs": 137.1, "baro_rate": -700, "seen_pos": 1.0}]}


@pytest.fixture
def clock(monkeypatch):
    fake = {"t": CLOCK_BASE}
    monkeypatch.setattr(poll_cycle, "now_s", lambda: fake["t"])
    return fake


@pytest.fixture
def directories(monkeypatch):
    state = {"vrs": 404, "adsbdb": 404}

    def make(name):
        def call(_key, timeout=None):
            answer = state[name]
            if isinstance(answer, Exception):
                raise answer
            return answer if isinstance(answer, tuple) else (answer, None)
        return call

    monkeypatch.setattr(enrich, "default_vrs_transport", make("vrs"))
    monkeypatch.setattr(enrich, "default_transport", make("adsbdb"))
    return state


def _run(clock, state_dir, snapshot, **kwargs):
    clock["t"] += 100
    return poll_cycle.run_once(
        snapshot=snapshot, state_dir=state_dir, geofence=GEOFENCE_PATH, **kwargs)


def _frame_rows(state_dir):
    with history_db.open_db(state_dir) as conn:
        return [tuple(r) for r in conn.execute(
            "SELECT route_source, route_directory, corroborated FROM runway_events ORDER BY id")]


def test_a_frame_cycle_adds_its_requests_and_identification_to_the_root_store(tmp_path, clock, directories):
    root = str(tmp_path)
    frame = os.path.join(root, "devices", "d_0000000a")
    os.makedirs(frame)
    directories["vrs"] = 404
    directories["adsbdb"] = OSError("down")
    _run(clock, frame, _snapshot("aaaaaa", "ZZZ1234"), ledger_root=root)
    assert _rows(root, "SELECT directory, outcome, n FROM route_requests ORDER BY 1") == [
        ("adsbdb", "failed", 1), ("vrs", "none", 1)]
    assert _rows(root, "SELECT route_source, route_directory, n FROM identifications") == [("miss", "", 1)]
    assert _rows(root, "SELECT prefix, count FROM unresolved_prefixes") == [("ZZZ", 1)]
    assert not os.path.exists(os.path.join(frame, "metrics.db"))


def test_two_frames_add_to_the_same_store(tmp_path, clock, directories):
    root = str(tmp_path)
    frames = [os.path.join(root, "devices", name) for name in ("d_0000000a", "d_0000000b")]
    for frame in frames:
        os.makedirs(frame)
    for index, frame in enumerate(frames):
        _run(clock, frame, _snapshot("aaaaa%d" % index, "ZZZ1234"), ledger_root=root)
    assert _rows(root, "SELECT SUM(n) FROM identifications") == [(2,)]
    assert _rows(root, "SELECT count FROM unresolved_prefixes") == [(2,)]


def test_a_broken_store_leaves_the_cycle_and_the_frame_history_as_they_are(tmp_path, clock, directories):
    healthy = str(tmp_path / "a")
    broken = str(tmp_path / "b")
    for root in (healthy, broken):
        os.makedirs(os.path.join(root, "devices", "d_0000000a"))
    with open(metrics_store.metrics_db_path(broken), "wb") as fh:
        fh.write(b"garbage" * 200)
    results, rows = [], []
    for root in (healthy, broken):
        clock["t"] = CLOCK_BASE
        frame = os.path.join(root, "devices", "d_0000000a")
        result = _run(clock, frame, _snapshot("aaaaaa", "ZZZ1234"), ledger_root=root)
        results.append((result["flight"] is not None, result["event_recorded"]))
        rows.append(_frame_rows(frame))
    assert results[0] == results[1] and results[1][0] is True
    assert rows[0] == rows[1] and rows[1]


def test_route_sources_corroboration_and_unresolved_rows_are_read_back(tmp_path):
    from datetime import datetime, timezone
    root = str(tmp_path)
    since = datetime(2026, 11, 1, tzinfo=timezone.utc)
    for source, corroborated in [("fresh_hit", True), ("cache_hit", True), ("cache_hit", None), ("miss", False)]:
        metrics_store.record_cycle(root, NOW, identification={
            "route_source": source, "route_directory": None, "corroborated": corroborated})
    metrics_store.record_cycle(root, NOW, identification={
        "route_source": None, "route_directory": None, "corroborated": True})
    metrics_store.record_cycle(root, "2026-09-01T10:00:00+00:00", identification={
        "route_source": "miss", "route_directory": None, "corroborated": False})
    metrics_store.record_cycle(root, NOW, unresolved=("AAA", "aaa1"))
    for _ in range(2):
        metrics_store.record_cycle(root, NOW, unresolved=("BBB", "bbb1"))
    conn = metrics_store.open_read(root)
    try:
        assert metrics_store.route_source_counts(conn, since) == {
            "fresh_hit": 1, "cache_hit": 2, "miss": 1, None: 1}
        assert metrics_store.corroboration_counts(conn, since) == {"True": 3, "None": 1, "False": 1}
        assert [(r[0], r[1]) for r in metrics_store.unresolved_rows(conn)] == [("BBB", 2), ("AAA", 1)]
    finally:
        conn.close()


def test_reading_before_any_write_gives_empty_answers_and_a_broken_file_raises(tmp_path):
    from datetime import datetime, timezone
    since = datetime(2026, 11, 1, tzinfo=timezone.utc)
    assert metrics_store.open_read(str(tmp_path)) is None
    assert metrics_store.route_source_counts(None, since) == {}
    assert metrics_store.corroboration_counts(None, since) == {}
    assert metrics_store.unresolved_rows(None) == []
    assert metrics_store.route_directory_counts(None, since) == {"vrs": 0, "adsbdb": 0}
    assert metrics_store.route_directory_stats(None, since)["vrs"]["reachable"] is None
    with open(metrics_store.metrics_db_path(str(tmp_path)), "wb") as fh:
        fh.write(b"not a database" * 50)
    conn = metrics_store.open_read(str(tmp_path))
    try:
        with pytest.raises(sqlite3.Error):
            metrics_store.unresolved_rows(conn)
    finally:
        conn.close()


def test_the_heartbeat_keeps_the_newest_run_and_detection_over_every_frame(tmp_path):
    root = str(tmp_path)
    a, b = metrics_store.frame_key("/state/devices/a"), metrics_store.frame_key("/state/devices/b")
    metrics_store.record_cycle(root, "2026-12-01T10:00:00+00:00", frame=a, detected=True)
    metrics_store.record_cycle(root, "2026-12-01T10:00:30+00:00", frame=b)
    metrics_store.record_cycle(root, "2026-12-01T10:01:00+00:00", frame=a)
    conn = metrics_store.open_read(root)
    try:
        assert metrics_store.heartbeat(conn) == {
            "pipeline_ts": "2026-12-01T10:01:00+00:00",
            "last_detection": "2026-12-01T10:00:00+00:00", "source_fault": False}
    finally:
        conn.close()


def test_the_heartbeat_is_empty_before_any_cycle_and_a_late_older_cycle_changes_nothing(tmp_path):
    root = str(tmp_path)
    assert metrics_store.heartbeat(None) == {"pipeline_ts": None, "last_detection": None, "source_fault": False}
    key = metrics_store.frame_key("/state")
    metrics_store.record_cycle(root, "2026-12-01T10:05:00+00:00", frame=key, detected=True, source_fault=True)
    metrics_store.record_cycle(root, "2026-12-01T10:00:00+00:00", frame=key, detected=True, source_fault=False)
    conn = metrics_store.open_read(root)
    try:
        assert metrics_store.heartbeat(conn) == {
            "pipeline_ts": "2026-12-01T10:05:00+00:00",
            "last_detection": "2026-12-01T10:05:00+00:00", "source_fault": True}
    finally:
        conn.close()


def test_a_source_fault_counts_while_its_frame_ran_recently_and_not_for_a_frame_that_stopped(tmp_path):
    root = str(tmp_path)
    old, live = metrics_store.frame_key("/state/devices/gone"), metrics_store.frame_key("/state/devices/live")
    metrics_store.record_cycle(root, "2026-12-01T09:00:00+00:00", frame=old, source_fault=True)
    metrics_store.record_cycle(root, "2026-12-01T10:00:00+00:00", frame=live)
    conn = metrics_store.open_read(root)
    try:
        assert metrics_store.heartbeat(conn)["source_fault"] is False
    finally:
        conn.close()
    metrics_store.record_cycle(root, "2026-12-01T10:00:30+00:00", frame=live, source_fault=True)
    conn = metrics_store.open_read(root)
    try:
        assert metrics_store.heartbeat(conn)["source_fault"] is True
    finally:
        conn.close()


def test_heartbeat_rows_of_frames_gone_for_longer_than_the_retention_are_pruned(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, "2026-10-01T10:00:00+00:00", frame=metrics_store.frame_key("/gone"))
    metrics_store.record_cycle(root, "2026-12-01T10:00:00+00:00", frame=metrics_store.frame_key("/live"))
    assert _rows(root, "SELECT COUNT(*) FROM heartbeat") == [(1,)]


def test_a_frame_cycle_writes_its_heartbeat_even_when_it_counted_nothing(tmp_path, clock, directories):
    root = str(tmp_path)
    frame = os.path.join(root, "devices", "d_0000000a")
    os.makedirs(frame)
    _run(clock, frame, {"ac": []}, ledger_root=root)
    conn = metrics_store.open_read(root)
    try:
        beat = metrics_store.heartbeat(conn)
    finally:
        conn.close()
    assert beat["pipeline_ts"] is not None and beat["last_detection"] is None
    assert beat["source_fault"] is False


def test_an_older_store_is_given_the_heartbeat_table_on_the_next_write(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, NOW, lookups=[("vrs", "found")])
    conn = sqlite3.connect(metrics_store.metrics_db_path(root))
    conn.execute("DROP TABLE heartbeat")
    conn.execute("PRAGMA user_version = 1")
    conn.commit()
    conn.close()
    metrics_store.record_cycle(root, NOW, frame=metrics_store.frame_key("/state"))
    assert _rows(root, "SELECT COUNT(*) FROM heartbeat") == [(1,)]
    assert _rows(root, "PRAGMA user_version") == [(metrics_store.SCHEMA_VERSION,)]
