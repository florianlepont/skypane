# SPDX-License-Identifier: AGPL-3.0-only
"""The promotion history of a hardware type: promotions told apart from stops, what ended each,
what the page lists and what it shows."""
import json

import pytest

from companion import release_history as history
from companion.pages import release_history_card as card
from server import fleet_db

TYPE = "xiao-ee02-13in3-spectra6"
PROMOTE, STOP = history.ACTION_PROMOTE, history.ACTION_STOP


def _event(action, ts, version=None, by="owner@example.test", critical=False):
    detail = {"version": version} if version else {}
    if critical:
        detail["critical"] = True
    return {"ts": ts, "actor_label": by, "action": action, "detail": json.dumps(detail)}


def test_the_newest_promotion_with_nothing_after_it_is_the_current_one():
    found = history.promotions([_event(PROMOTE, 300, "fw-v1.2.0", critical=True)])
    assert [(p.version, p.end, p.critical, p.by) for p in found] == [
        ("fw-v1.2.0", history.END_CURRENT, True, "owner@example.test")]


def test_a_promotion_ends_replaced_by_the_next_one_or_stopped_by_a_clear():
    events = [
        _event(PROMOTE, 400, "fw-v1.3.0"), _event(STOP, 300), _event(PROMOTE, 200, "fw-v1.2.0"),
        _event(PROMOTE, 100, "fw-v1.1.0")]
    found = history.promotions(events)
    assert [(p.version, p.end, p.replaced_by) for p in found] == [
        ("fw-v1.3.0", history.END_CURRENT, ""),
        ("fw-v1.2.0", history.END_STOPPED, ""),
        ("fw-v1.1.0", history.END_REPLACED, "fw-v1.2.0")]


def test_a_stop_is_not_listed_and_a_row_without_a_version_is_skipped():
    events = [_event(STOP, 300), _event(PROMOTE, 200), _event(PROMOTE, 100, "fw-v1.0.0")]
    assert [p.version for p in history.promotions(events)] == ["fw-v1.0.0"]


def test_a_detail_that_is_not_json_is_ignored():
    event = {"ts": 100, "actor_label": "x", "action": PROMOTE, "detail": "{not json"}
    assert history.promotions([event]) == ()


def test_the_history_lists_the_newest_few_promotions():
    events = [_event(PROMOTE, 1000 - n, "fw-v1.%d.0" % n) for n in range(history.SHOWN + 3)]
    assert len(history.promotions(events)) == history.SHOWN


def _seed(state_dir):
    conn = fleet_db.connect(state_dir)
    try:
        actor = fleet_db.AuditActor(None, "owner@example.test", "203.0.113.9")
        with fleet_db.transaction(conn):
            for now, action, version, other in (
                    (100, PROMOTE, "fw-v1.0.0", TYPE), (200, PROMOTE, "fw-v1.1.0", TYPE),
                    (300, PROMOTE, "fw-v9.9.9", "other-type")):
                fleet_db.audit_append(
                    conn, actor, action, "release", other, "ok", {"version": version}, now=now)
            fleet_db.audit_append(
                conn, actor, PROMOTE, "release", TYPE, "failed", {"version": "fw-v0.0.1"}, now=400)
    finally:
        conn.close()


def test_the_history_reads_the_type_s_successful_events_from_the_audit_log(tmp_path):
    _seed(str(tmp_path))
    found = history.history_for(str(tmp_path), TYPE)
    assert [(p.version, p.end) for p in found] == [
        ("fw-v1.1.0", history.END_CURRENT), ("fw-v1.0.0", history.END_REPLACED)]


def test_the_history_of_a_missing_state_is_empty_and_never_raises(tmp_path):
    assert history.history_for(str(tmp_path / "missing"), TYPE) == ()


@pytest.mark.parametrize("critical", (False, True))
def test_the_history_section_names_version_author_ending_and_a_critical_mark(critical):
    promotions = history.promotions([
        _event(PROMOTE, 200, "fw-v1.2.0", critical=critical),
        _event(PROMOTE, 100, "fw-v1.1.0")])
    html = card.history_html(TYPE, promotions)
    assert "data-console-only" in html and " hidden" in html
    assert "Promotion history" in html and "fw-v1.2.0" in html and "fw-v1.1.0" in html
    assert "Promoted by owner@example.test" in html and "replaced by fw-v1.2.0" in html
    assert ("Critical" in html) is critical


def test_the_history_section_is_absent_without_a_promotion():
    assert card.history_html(TYPE, ()) == ""
