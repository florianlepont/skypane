# SPDX-License-Identifier: AGPL-3.0-only
"""The pure offer, reconcile and view functions of the firmware release
registry: they read a registry document and a device report passed in as
arguments and return a value. Nothing here opens, reads or writes a file or
reads the clock, so the offer gate, the outcome transitions and the Update
page's view model are testable without a filesystem. The version ordering
and the constants those functions read are defined in
`server/firmware/versions.py` and re-exported here; the schedule's rule set
lives in `server/firmware/offer_policy.py`.
`server/firmware/registry.py` imports every name defined or re-exported
here and re-exports it, so callers keep one import.
"""
import copy
from datetime import datetime, timedelta, timezone

from server import hardware
from server.firmware import offer_policy
from server.firmware.versions import (  # noqa: F401
    COUNTED_FAILURES,
    FLOOR_VERSION,
    MAX_ATTEMPTS,
    RESULT_TOKENS,
    VERSION_MAX_LEN,
    VERSION_RE,
    at_or_above_floor,
    parse_version,
)


# --- Document and report readers -----------------------------------------
#
# Pure lookups over a registry document, a device entry and a schedule.

def _document_type(registry):
    """The hardware type a registry document belongs to; a document
    without the field is the legacy one.
    """
    value = registry.get("hardware_type") if isinstance(registry, dict) else None
    return value if isinstance(value, str) else hardware.LEGACY_KEY


def _entry_type(entry):
    """The hardware type stamped on a device entry: the stored value
    (the UNRESOLVED_TYPE sentinel included, unchanged), or the legacy
    type for an entry written before the field existed.
    """
    stored = entry.get("hardware_type") if isinstance(entry, dict) else None
    return stored if isinstance(stored, str) else hardware.LEGACY_KEY


def _find_release(registry, version):
    for release in registry.get("releases", []):
        if release.get("version") == version:
            return release
    return None


def _newest_event_for_schedule(schedule_id, device_report, ignore_devices=()):
    newest = None
    for device_id, device_entry in device_report.get("devices", {}).items():
        if device_id in ignore_devices:
            continue
        for event in device_entry.get("events", []):
            if event.get("schedule_id") != schedule_id:
                continue
            if newest is None or event.get("seq", -1) > newest.get("seq", -1):
                newest = event
    return newest


def _installed_devices(schedule):
    """Ids of the frames already recorded as having installed `schedule`."""
    installed_by = schedule.get("installed_by") if schedule is not None else None
    return installed_by if isinstance(installed_by, dict) else {}


def acknowledged(schedule, device_report):
    """The single rule for "a device has started": the newest event
    recorded for this schedule id, across every device that has not
    already installed it. An "offered" event, or any "result" whose
    token is not "deferred-battery", means a device has started -- no
    event at all, or a newest "deferred-battery" refusal, means none has.
    A frame that has installed the schedule is finished with it and no
    longer holds it, so the schedule can still be cancelled or replaced
    while no other frame has started.
    """
    if schedule is None:
        return False
    newest = _newest_event_for_schedule(
        schedule.get("id"), device_report, _installed_devices(schedule))
    if newest is None:
        return False
    if newest.get("kind") == "offered":
        return True
    if newest.get("kind") == "result":
        return newest.get("token") != "deferred-battery"
    return False


# --- Pure offer, reconcile and view functions ---------------------------
#
# No I/O, no clock reads: every timestamp this section needs is a
# parameter. This is what keeps the offer gate, the outcome transitions
# and the view model testable without a filesystem.

def compute_offer(registry, device_entry, battery_low_active, base_url, device_id=None):
    """The device offer for the administrator's explicit schedule, or
    None. Deliberately has no quiet-hours or display-off parameter at
    all -- a scheduled update goes out at the frame's next wake whatever
    the mode, so only these inputs ever decide whether an offer is
    served. The rule set itself lives in `offer_policy.scheduled_rules`;
    a `device_id` judges the attempts rule by that frame's own failures.
    """
    return offer_policy.scheduled_rules(
        registry, device_entry, battery_low_active, base_url, device_id=device_id)[0]


def _collect_events(device_report, min_seq, hardware_type=hardware.LEGACY_KEY):
    """(seq, event, reporting device's fw_version, device id) for every
    event with seq > min_seq across every device of `hardware_type`,
    oldest first.
    """
    collected = []
    for device_id, device_entry in device_report.get("devices", {}).items():
        if _entry_type(device_entry) != hardware_type:
            continue
        fw_version = device_entry.get("fw_version")
        for event in device_entry.get("events", []):
            seq = event.get("seq")
            if not isinstance(seq, int) or isinstance(seq, bool) or seq <= min_seq:
                continue
            collected.append((seq, event, fw_version, device_id))
    collected.sort(key=lambda item: item[0])
    return collected


def _a_frame_is_still_due(registry, device_report, hardware_type):
    """True when some frame of `hardware_type` that has not installed the
    current schedule would still be offered it. The offer rule itself
    decides, with each frame's own attempts, so a frame below the floor,
    one whose attempts are used up and one already on the target release
    are never waited for.
    """
    installed = _installed_devices(registry.get("schedule"))
    for device_id, device_entry in device_report.get("devices", {}).items():
        if device_id in installed or _entry_type(device_entry) != hardware_type:
            continue
        if compute_offer(registry, device_entry, False, "", device_id=device_id) is not None:
            return True
    return False


# --- Reconcile -----------------------------------------------------------
#
# One pass folds every unreconciled result event into the document: the
# frame's own row for the release, its last result, the schedule's
# informational counters and the type-level last outcome; after the batch the
# schedule is settled.

# The breaker: a release pauses itself for a type when this many distinct
# owners have a frame that fails it, or rolls back from it, within this many
# seconds of its promotion (or, with no promotion, of its schedule). The owner
# is the one fleet.db holds for the frame, never anything a device sends; a
# frame with no known owner counts as an owner of its own. One owner can
# therefore never trip the breaker, however many frames they own; the
# per-frame attempts bound still stops each of those frames. The count is of
# owners so that a single account cannot pause a release for everyone else.
BREAKER_EARLY_WINDOW_S = 72 * 3600
BREAKER_DISTINCT_OWNERS = 2
_MAX_OWNER_ID = 2 ** 53

# The most attempts one frame's row can hold: the loader's own bound.
_MAX_ROW_ATTEMPTS = MAX_ATTEMPTS * 4
_MAX_DEVICE_ID_CHARS = 64


def _valid_owner(value):
    return (isinstance(value, int) and not isinstance(value, bool)
            and 0 <= value <= _MAX_OWNER_ID)


class _Batch:
    """What one reconcile pass collects besides the document's changes,
    and the owner map it reads (frame key to user id).
    """

    def __init__(self, owners=None):
        self.owners = owners if isinstance(owners, dict) else {}
        self.outcomes = []
        self.installed_seen = False
        self.exhausted = False
        self.exhausted_fw = None


def _usable_device_id(device_id):
    return isinstance(device_id, str) and 1 <= len(device_id) <= _MAX_DEVICE_ID_CHARS


def _policy_for_write(registry):
    """The document's policy object with every map present, created when
    the document has none.
    """
    policy = registry.get("policy")
    if not isinstance(policy, dict):
        policy = registry["policy"] = {}
    policy.setdefault("recommended", None)
    for key in ("paused", "devices", "last_result", "breaker"):
        if not isinstance(policy.get(key), dict):
            policy[key] = {}
    return policy


def _device_row(policy, version, device_id):
    rows = policy["devices"].setdefault(version, {})
    return rows.setdefault(device_id, {
        "attempts": 0, "last_token": None, "last_at": None, "installed_at": None,
    })


def _record_install(registry, device_id, version, now):
    """Record an installation on the frame's row and last result, and on
    the release's install history the first time this frame installs it.
    Only a release of this document is accounted.
    """
    release = _find_release(registry, version)
    if release is None:
        return
    if _usable_device_id(device_id):
        policy = _policy_for_write(registry)
        row = _device_row(policy, version, device_id)
        if row["installed_at"] is not None:
            return
        row["installed_at"] = now
        policy["last_result"][device_id] = {
            "kind": "installed", "version": version, "token": "installed", "at": now,
        }
    release["installed_at"].append(now)


def _record_failure(registry, device_id, version, token, event, now, owner=None):
    """Count a failure or rollback on the frame's row for the release and
    keep it as the frame's last result. The new attempt count, or None
    when the release or the frame id is not one to account. `owner` is the
    frame's owner as the fleet database knows it, or None.
    """
    if _find_release(registry, version) is None or not _usable_device_id(device_id):
        return None
    policy = _policy_for_write(registry)
    row = _device_row(policy, version, device_id)
    row["attempts"] = min(row["attempts"] + 1, _MAX_ROW_ATTEMPTS)
    row["last_token"] = token
    row["last_at"] = now
    policy["last_result"][device_id] = {
        "kind": "rollback" if token == "rollback" else "failed",
        "version": version, "token": token, "at": now,
    }
    _note_early_failure(registry, device_id, version, token, event, now, owner)
    return row["attempts"]


def _parse_time(text):
    """An aware datetime for an ISO timestamp (a naive one reads as UTC),
    or None when it is not one.
    """
    if not isinstance(text, str):
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def _early_anchor(registry, version):
    """The time the early-failure window of `version` starts from: its
    promotion when it is the recommended release, else its schedule, else
    None (a release that is neither has no window).
    """
    policy = registry.get("policy")
    pointer = policy.get("recommended") if isinstance(policy, dict) else None
    if isinstance(pointer, dict) and pointer.get("version") == version:
        return _parse_time(pointer.get("set_at"))
    schedule = registry.get("schedule")
    if isinstance(schedule, dict) and schedule.get("version") == version:
        return _parse_time(schedule.get("scheduled_at"))
    return None


def _note_early_failure(registry, device_id, version, token, event, now, owner=None):
    """Keep this frame's failure as breaker evidence when the event's own
    time falls in the release's window, with its owner when one is known.
    An unreadable event time counts as the time of the reconcile.
    """
    anchor = _early_anchor(registry, version)
    if anchor is None:
        return
    at = event.get("at") if _parse_time(event.get("at")) is not None else now
    happened = _parse_time(at)
    if happened is None or not anchor <= happened < anchor + timedelta(
            seconds=BREAKER_EARLY_WINDOW_S):
        return
    policy = _policy_for_write(registry)
    row = {"token": token, "at": at}
    if _valid_owner(owner):
        row["owner"] = owner
    policy["breaker"].setdefault(version, {})[device_id] = row


def breaker_owner_count(rows):
    """How many distinct owners the breaker's evidence rows of one release
    stand for: rows of one stored owner count once, a row with no stored
    owner counts on its own.
    """
    if not isinstance(rows, dict):
        return 0
    return len({
        ("owner", row["owner"]) if _valid_owner(row.get("owner")) else ("frame", device_id)
        for device_id, row in rows.items() if isinstance(row, dict)
    })


def _fill_missing_owners(rows, owners):
    """Give evidence recorded before owners were kept the owner the fleet
    database now reports for its frame; a frame it does not know stays
    unowned.
    """
    for device_id, row in rows.items():
        if not isinstance(row, dict):
            continue
        if not _valid_owner(row.get("owner")) and _valid_owner(owners.get(device_id)):
            row["owner"] = owners[device_id]


def _trip_breakers(registry, now, batch):
    """Pause every release with evidence from enough distinct owners that
    is not paused already (an administrator's pause is left as it is). The
    pause's `frames` field holds the number of owners counted (the name is
    kept so the stored document stays readable by earlier releases).
    """
    policy = registry.get("policy")
    if not isinstance(policy, dict) or not isinstance(policy.get("breaker"), dict):
        return
    policy = _policy_for_write(registry)
    for version in sorted(policy["breaker"]):
        rows = policy["breaker"][version]
        _fill_missing_owners(rows, batch.owners)
        owner_count = breaker_owner_count(rows)
        if owner_count < BREAKER_DISTINCT_OWNERS or version in policy["paused"]:
            continue
        policy["paused"][version] = {
            "by": "breaker", "at": now, "reason": "early_failures",
            "frames": owner_count,
            "tokens": sorted({row["token"] for row in rows.values()}),
        }
        batch.outcomes.append(("paused", version, "early_failures"))


def _fold_installed(registry, schedule, device_id, version, now, batch):
    if schedule is not None:
        installed_by = schedule.setdefault("installed_by", {})
        if device_id in installed_by:
            return
        installed_by[device_id] = now
        batch.installed_seen = True
        batch.outcomes.append(("installed", version, None))
    _record_install(registry, device_id, version, now)
    registry["last_outcome"] = {
        "kind": "installed", "version": version, "back_on": None, "at": now,
    }


def _fold_failure(registry, schedule, device_id, version, event, fw_version, now, batch):
    token = event.get("token")
    attempts = _record_failure(
        registry, device_id, version, token, event, now, batch.owners.get(device_id))
    if schedule is not None:
        schedule["attempts"] = schedule.get("attempts", 0) + 1
        schedule["last_result"] = token
        if attempts is not None and attempts >= MAX_ATTEMPTS:
            batch.exhausted = True
            batch.exhausted_fw = fw_version
    if token == "rollback":
        registry["last_outcome"] = {
            "kind": "rollback", "version": version, "back_on": fw_version, "at": now,
        }


def _fold_event(registry, event, device_id, fw_version, now, batch):
    """Apply one result event. Attempts and the schedule's own state move
    only for an event of the current schedule's id; any other event still
    refreshes the frame's row and the type-level last outcome.
    """
    token = event.get("token")
    schedule = registry.get("schedule")
    if schedule is not None and event.get("schedule_id") != schedule.get("id"):
        schedule = None
    if schedule is not None:
        if token in ("trial", "deferred-battery"):
            return
        version = schedule["version"]
    else:
        version = event.get("version")
    if token == "installed":
        _fold_installed(registry, schedule, device_id, version, now, batch)
    elif token in COUNTED_FAILURES:
        _fold_failure(registry, schedule, device_id, version, event, fw_version, now, batch)


def _settle_schedule(registry, device_report, hardware_type, now, batch):
    """Decided once the whole batch is applied and reconciled_seq has
    moved. When no frame of the type is still due for the schedule it is
    cleared if a frame installed it in this batch, else marked failed if a
    frame used up its attempts on it in this batch; otherwise it stays.
    """
    if not (batch.installed_seen or batch.exhausted):
        return
    schedule = registry.get("schedule")
    if schedule is None or _a_frame_is_still_due(registry, device_report, hardware_type):
        return
    if batch.exhausted:
        batch.outcomes.append(("failed", schedule["version"], batch.exhausted_fw))
    if batch.installed_seen:
        registry["schedule"] = None
        return
    schedule["state"] = "failed"
    schedule["failed_at"] = now
    registry["last_outcome"] = {
        "kind": "failed", "version": schedule["version"],
        "back_on": batch.exhausted_fw, "at": now,
    }


def reconcile(registry, device_report, now, owners=None):
    """Turn every unreconciled device report event into a registry
    update and a list of outcomes. Deep-copies `registry` -- neither input
    is ever mutated. A result for a release of the document is recorded
    per frame and release (attempts, install time, last result); the
    schedule's own attempts only count as information, and the schedule
    fails only when a frame has used up its attempts on it and no other
    frame of the type is still due. An "installed" result of the current
    schedule is recorded per frame in the schedule's `installed_by`, and
    the schedule is cleared once no other frame of the type is still due
    for it, so a release scheduled for a hardware type reaches every frame
    of that type. reconciled_seq always advances to the highest seq seen,
    offered events included, so a replay with unchanged input produces
    no new outcome and no change. `owners` maps a frame's report key to the
    user id that owns it in the fleet database (resolved by the caller,
    never from the device report); a frame it does not list is unowned and
    counts as an owner of its own in the breaker.
    """
    new_registry = copy.deepcopy(registry)
    batch = _Batch(owners)
    highest_seq = new_registry.get("reconciled_seq", 0)
    doc_type = _document_type(new_registry)

    for seq, event, fw_version, device_id in _collect_events(
            device_report, highest_seq, doc_type):
        highest_seq = max(highest_seq, seq)
        if event.get("kind") == "result":
            _fold_event(new_registry, event, device_id, fw_version, now, batch)

    new_registry["reconciled_seq"] = highest_seq
    _trip_breakers(new_registry, now, batch)
    _settle_schedule(new_registry, device_report, doc_type, now, batch)
    return new_registry, batch.outcomes


def _most_recent_device_entry(device_report, hardware_type=hardware.LEGACY_KEY):
    """The device entry of `hardware_type` with the latest reported_at --
    the per-device map stays (so multiple devices are not ruled out) but
    the Update page shows one frame's state (single-frame UI).
    """
    best = None
    best_reported_at = None
    for device_entry in device_report.get("devices", {}).values():
        if _entry_type(device_entry) != hardware_type:
            continue
        reported_at = device_entry.get("reported_at")
        if reported_at is None:
            continue
        if best_reported_at is None or reported_at > best_reported_at:
            best = device_entry
            best_reported_at = reported_at
    return best


def _newest_release_published_at(registry):
    published_ats = [r.get("published_at") for r in registry.get("releases", []) if r.get("published_at")]
    return max(published_ats) if published_ats else None


def _direction_from_running(version, running_version):
    """"newer" or "older" when `version` orders above or below the running
    release, None when they tie on (major, minor, patch) or either side
    does not parse -- so the Update page words a lower version as a
    rollback and never guesses when it cannot compare.
    """
    candidate = parse_version(version)
    running = parse_version(running_version)
    if candidate is None or running is None or candidate == running:
        return None
    return "newer" if candidate > running else "older"


def _policy_object(registry):
    """The document's policy object; empty when it is missing or not a
    mapping, so a view of a hand-built or unreadable document never raises.
    """
    policy = registry.get("policy")
    return policy if isinstance(policy, dict) else {}


def _recommended_pointer(registry):
    pointer = _policy_object(registry).get("recommended")
    return pointer if isinstance(pointer, dict) else None


def _paused_map(registry):
    paused = _policy_object(registry).get("paused")
    return {
        version: pause for version, pause in paused.items() if isinstance(pause, dict)
    } if isinstance(paused, dict) else {}


def _pause_view(pause):
    return {
        "by": pause.get("by"), "reason": pause.get("reason"),
        "frames": pause.get("frames"), "at": pause.get("at"),
    }


def _policy_view(registry):
    """The administrator's summary of the type's policy: the recommended
    pointer (version, critical flag, when it was set, the owner summary) and
    the paused releases, ordered by version.
    """
    pointer = _recommended_pointer(registry)
    recommended = None
    if pointer is not None:
        summary = pointer.get("summary")
        summary = summary if isinstance(summary, dict) else {}
        recommended = {
            "version": pointer.get("version"),
            "critical": pointer.get("critical") is True,
            "set_at": pointer.get("set_at"),
            "summary": {"en": summary.get("en", ""), "fr": summary.get("fr", "")},
        }
    paused = [
        dict(_pause_view(pause), version=version)
        for version, pause in sorted(
            _paused_map(registry).items(),
            key=lambda item: (parse_version(item[0]) or (0, 0, 0), item[0]))
    ]
    return {"recommended": recommended, "paused": paused}


def _release_views(registry, running_version):
    """The Update page's per-release rows, newest published first.

    `running` marks the one release whose version is the frame's
    reported X-Fw-Version. `installed_at` stays the raw list of every
    over-the-air install this release has had (only an "installed"
    result appends to it), so it is history, not proof of what runs now.

    `installed_now_at` is the time to print beside the running release's
    check mark, and it is only honest when that release's newest OTA
    install is also the newest OTA install of any release: a frame
    reached again by USB flash, or rolled forward by a later OTA install
    of another release that was then flashed over, would otherwise show
    an install time that was overtaken. ISO timestamps compare
    lexicographically, the same way `_newest_release_published_at()`
    does. A failed or rolled-back attempt never appends to
    `installed_at`, so it cannot move this. It is None on every
    non-running row.

    `direction` orders the release against the running one: "newer",
    "older", or None (running itself, equal, or not comparable).
    """
    floor_version = registry.get("floor_version", FLOOR_VERSION)
    releases = sorted(
        registry.get("releases", []), key=lambda r: r.get("published_at") or "", reverse=True)
    newest_install_anywhere = max(
        (r["installed_at"][-1] for r in releases if r.get("installed_at")), default=None)
    pointer = _recommended_pointer(registry)
    paused = _paused_map(registry)
    views = []
    for release in releases:
        version = release.get("version")
        installed_at = release.get("installed_at", [])
        recommended = pointer is not None and pointer.get("version") == version
        running = running_version is not None and version == running_version
        installed_now_at = None
        if running and installed_at and installed_at[-1] >= newest_install_anywhere:
            installed_now_at = installed_at[-1]
        views.append({
            "version": version,
            "released_at": release.get("released_at"),
            "notes": release.get("notes", []),
            "installed_at": installed_at,
            "bench": release.get("bench", False),
            "running": running,
            "installed_now_at": installed_now_at,
            "direction": _direction_from_running(version, running_version),
            "installable": (
                at_or_above_floor(version, floor_version) and version != running_version
            ),
            "recommended": recommended,
            "paused": _pause_view(paused[version]) if version in paused else None,
            "critical": recommended and pointer.get("critical") is True,
        })
    return views


def _named_device_entry(device_report, device_id, hardware_type):
    """The report entry of the frame `device_id` when it is a frame of
    `hardware_type`; None for an unknown frame or one of another type, so a
    view built for one frame never reads another frame's data.
    """
    entry = device_report.get("devices", {}).get(device_id)
    if not isinstance(entry, dict) or _entry_type(entry) != hardware_type:
        return None
    return entry


def update_view(registry, device_report, now, device_id=None):
    """The Update page's view model. `now` is accepted for signature
    symmetry with the rest of this pure section; the derivation below
    never reads the clock. Without a `device_id` the running version and
    report time are the most recently reporting frame of the document's
    type; with one they are that frame's own, and an unknown frame has none.
    """
    del now
    hardware_type = _document_type(registry)
    if device_id is None:
        device_entry = _most_recent_device_entry(device_report, hardware_type) or {}
    else:
        device_entry = _named_device_entry(device_report, device_id, hardware_type) or {}
    running_version = device_entry.get("fw_version")
    reported_at = device_entry.get("reported_at")

    schedule = registry.get("schedule")
    last_outcome = registry.get("last_outcome")

    rollback = None
    if last_outcome is not None and last_outcome.get("kind") == "rollback":
        rollback = {"version": last_outcome.get("version"), "back_on": last_outcome.get("back_on")}

    cancellable = False
    if schedule is not None and schedule.get("state") == "scheduled":
        if acknowledged(schedule, device_report):
            state = "in_progress"
            state_at = _newest_event_for_schedule(
                schedule.get("id"), device_report, _installed_devices(schedule))
            state_at = state_at.get("at") if state_at else None
        else:
            state = "scheduled"
            state_at = schedule.get("scheduled_at")
            cancellable = True
    elif schedule is not None and schedule.get("state") == "failed":
        state = "failed"
        state_at = schedule.get("failed_at")
    elif (
        schedule is None and last_outcome is not None
        and last_outcome.get("kind") == "installed"
        and last_outcome.get("version") == running_version
    ):
        state = "installed"
        state_at = last_outcome.get("at")
    else:
        state = "available"
        state_at = _newest_release_published_at(registry)

    releases = _release_views(registry, running_version)

    return {
        "running_version": running_version,
        "reported_at": reported_at,
        "state": state,
        "state_at": state_at,
        "cancellable": cancellable,
        "rollback": rollback,
        # The version the current schedule targets, or None with no
        # schedule -- so the Update page can say WHICH release is
        # scheduled/in progress/failed and tag its history row, without
        # re-deriving the schedule's own rule.
        "target_version": schedule.get("version") if schedule is not None else None,
        "releases": releases,
        "policy": _policy_view(registry),
    }
