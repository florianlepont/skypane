# SPDX-License-Identifier: AGPL-3.0-only
"""The administrator's release brakes: the fleet Versions page and the five
POSTs behind it (promote a release, cancel the promotion, pause, resume and
mark critical).

Security invariants:
- Every route is administrator-only and every POST carries the anti-forgery
  token; a plain user and an anonymous caller never reach a handler.
- The hardware type must be one of this host's available types and the
  version must match the release pattern within its length cap before either
  is used or rendered; anything else is refused with a fixed message and
  changes nothing.
- The owner note is never read from the request: it is the release's own first
  note, taken from the registry and cut to a fixed length. No free text of the
  request reaches the registry, a page or an Activity row.
- A promotion, a resume and a critical marking ask first on a page that names
  the release; pausing and cancelling the promotion are the safe direction and
  act at once. Every attempt, refused or not, writes one Activity row with its
  outcome; a registry that cannot be locked or read answers with the generic
  failure and the row says "failed".
- No device address or token is read or written here: frame counts come from
  the per-frame facts the companion already keys by its own frame id.
"""
from urllib.parse import parse_qs

from companion import audit, device_scope, firmware_frames, i18n, release_history, route_types
from companion.console import flash as console_flash
from companion.pages import release_policy_card as card, update_page
from server import hardware, history_db
from server.firmware import registry as firmware_registry
from server.firmware import versions

# What the registry can fail with: a lock that cannot be taken in time, a file
# that cannot be written, a document that cannot be read.
_REGISTRY_ERRORS = (OSError, TimeoutError, ValueError)

_FLASH_PREFIX = "release_policy."
FLASH_INVALID = _FLASH_PREFIX + "invalid"
FLASH_FAILED = _FLASH_PREFIX + "failed"

ACTION_RECOMMEND = "release.recommend"
ACTION_CLEAR = "release.recommend_clear"
ACTION_PAUSE = "release.pause"
ACTION_RESUME = "release.resume"
ACTION_CRITICAL = "release.critical"
ACTION_RETRY = "release.retry"

# (flash key suffix, tone, title, detail) per result of a registry call. The
# registry's own result words name the key, so a refusal reads as what it was.
_RESULTS = (
    ("recommended", "success",
     i18n.msg("release_policy.flash_recommended", "Release promoted"),
     i18n.msg("release_policy.flash_recommended_detail", "{version} is now promoted.")),
    ("cleared", "success",
     i18n.msg("release_policy.flash_cleared", "Promotion stopped"),
     i18n.msg(
         "release_policy.flash_cleared_detail",
         "No release is promoted. Frames are not updated automatically.")),
    ("paused", "success",
     i18n.msg("release_policy.flash_paused", "Release paused"),
     i18n.msg(
         "release_policy.flash_paused_detail", "{version} is no longer offered to any frame.")),
    ("resumed", "success",
     i18n.msg("release_policy.flash_resumed", "Release resumed"),
     i18n.msg("release_policy.flash_resumed_detail", "{version} can be offered again.")),
    ("critical", "success",
     i18n.msg("release_policy.flash_critical", "Release marked critical"),
     i18n.msg(
         "release_policy.flash_critical_detail",
         "{version} installs even on frames that ask first, never on a low battery or "
         "in quiet hours.")),
    ("not_critical", "success",
     i18n.msg("release_policy.flash_not_critical", "Release no longer critical"),
     i18n.msg(
         "release_policy.flash_not_critical_detail",
         "{version} is offered like any promoted release.")),
    ("reset", "success",
     i18n.msg("release_policy.flash_reset", "Attempts reset"),
     i18n.msg(
         "release_policy.flash_reset_detail",
         "That frame gets its attempts back on {version}. Other frames do not change.")),
    ("no_attempts", "error",
     i18n.msg("release_policy.flash_no_attempts", "Nothing to retry"),
     i18n.msg(
         "release_policy.flash_no_attempts_detail",
         "That frame still has attempts left on this release. Nothing was changed.")),
    ("unknown_frame", "error",
     i18n.msg("release_policy.flash_unknown_frame", "Frame not found"),
     i18n.msg(
         "release_policy.flash_unknown_frame_detail",
         "No frame of this type matches. Nothing was changed.")),
    ("invalid", "error",
     i18n.msg("release_policy.flash_invalid", "That request was not valid"),
     i18n.msg("release_policy.flash_invalid_detail", "Nothing was changed.")),
    ("unknown", "error",
     i18n.msg("release_policy.flash_unknown", "Release not found"),
     i18n.msg(
         "release_policy.flash_unknown_detail",
         "That release is not published for this hardware type. Nothing was changed.")),
    ("bench", "error",
     i18n.msg("release_policy.flash_bench", "Bench build"),
     i18n.msg(
         "release_policy.flash_bench_detail",
         "A bench build cannot be promoted. Nothing was changed.")),
    ("below_floor", "error",
     i18n.msg("release_policy.flash_below_floor", "Release too old"),
     i18n.msg(
         "release_policy.flash_below_floor_detail",
         "This release is below the oldest version frames accept. Nothing was changed.")),
    ("image_missing", "error",
     i18n.msg("release_policy.flash_image_missing", "Release file missing"),
     i18n.msg(
         "release_policy.flash_image_missing_detail",
         "The image file of this release is missing on the server. Nothing was changed.")),
    ("is_paused", "error",
     i18n.msg("release_policy.flash_is_paused", "Release is paused"),
     i18n.msg(
         "release_policy.flash_is_paused_detail",
         "Resume it before promoting it. Nothing was changed.")),
    ("already_paused", "error",
     i18n.msg("release_policy.flash_already_paused", "Already paused"),
     i18n.msg("release_policy.flash_already_paused_detail", "Nothing was changed.")),
    ("not_paused", "error",
     i18n.msg("release_policy.flash_not_paused", "Not paused"),
     i18n.msg("release_policy.flash_not_paused_detail", "Nothing was changed.")),
    ("not_recommended", "error",
     i18n.msg("release_policy.flash_not_promoted", "Not the promoted release"),
     i18n.msg(
         "release_policy.flash_not_promoted_detail",
         "Only the promoted release can be marked critical. Nothing was changed.")),
    ("failed", "error",
     i18n.msg("release_policy.flash_failed", "Release change failed"),
     i18n.msg(
         "release_policy.flash_failed_detail",
         "Nothing was changed. Try again; the Activity page has the record.")),
)

for _suffix, _tone, _title, _detail in _RESULTS:
    console_flash.register_flash(_FLASH_PREFIX + _suffix, _tone, _title, _detail)


class _Request:
    """The validated fields of one POST: its form, hardware type and version."""

    def __init__(self, form, hardware_type, version):
        self.form = form
        self.hardware_type = hardware_type
        self.version = version

    @property
    def confirmed(self):
        return self.form.get(card.CONFIRM_FIELD) == "yes"


def _version_ok(version):
    return (
        isinstance(version, str) and len(version) <= versions.VERSION_MAX_LEN
        and versions.VERSION_RE.match(version) is not None)


def _request(h, with_version=True):
    """A `_Request`, or None when the hardware type or the version is not
    usable (checked before either is used or rendered)."""
    form = h.read_form()
    hardware_type = update_page.posted_type(form.get(card.TYPE_FIELD))
    version = form.get(card.VERSION_FIELD) or ""
    if hardware_type is None or (with_version and not _version_ok(version)):
        return None
    return _Request(form, hardware_type, version if with_version else "")


def _redirect(h, key, version="", hardware_type=None):
    """Send the administrator back to the page, open on `hardware_type` when it
    is known, with the flash `key` queued."""
    params = {"version": version} if version else {}
    return h.redirect(
        card.page_route(hardware_type),
        set_cookie=console_flash.queue_flash(key, **params))


def _invalid(h):
    """Refuse a request whose type or version is unusable. The page opens on
    the posted type when that is one of this host's, otherwise on its default."""
    posted = h.read_form().get(card.TYPE_FIELD)
    known = posted if posted in hardware.available_types() else None
    return _redirect(h, FLASH_INVALID, hardware_type=known)


def _flash_key(result):
    return _FLASH_PREFIX + result


def _refusal_key(result):
    """The flash key of a refusal: promoting a paused release is refused with
    "paused", which also names the success of pausing, so it has a key of its own."""
    return _flash_key("is_paused" if result == "paused" else result)


def _audit(h, action, request, outcome, **detail):
    audit.record_standalone(h, action, "release", request.hardware_type, outcome, detail or None)


def _call(function, *args, **kwargs):
    """What `function` returns, or None when the registry cannot be used."""
    try:
        return function(*args, **kwargs)
    except _REGISTRY_ERRORS:
        return None


def _finish(h, request, action, result, success, **detail):
    """Audit and answer a registry call: `result` in `success` is an "ok" row
    and its own flash, a refusal is a "failed" row with the refusal's flash,
    and None (the registry could not be used) the generic failure."""
    if result is None:
        _audit(h, action, request, "failed", version=request.version, **detail)
        return _redirect(h, FLASH_FAILED, hardware_type=request.hardware_type)
    ok = result in success
    _audit(h, action, request, "ok" if ok else "failed", version=request.version, **detail)
    key = _flash_key(result) if ok else _refusal_key(result)
    return _redirect(h, key, request.version, request.hardware_type)


def _page(h, body_html):
    return h._console_page(card.PAGE_ROUTE, card.PAGE_TITLE, body_html, omit_title=True)


def _release_of(state_dir, hardware_type, version):
    """(type document, release row or None); the document is None when it
    cannot be read."""
    registry = _call(firmware_registry.load_registry, state_dir, hardware_type)
    if registry is None:
        return None, None
    release = next((r for r in registry["releases"] if r.get("version") == version), None)
    return registry, release


def _promotion_refusal(registry, release, version):
    """The registry's refusal word for a release that cannot be promoted, or
    None. The same order the registry applies; a missing image file is only
    known when the pointer is stored."""
    if release is None:
        return "unknown"
    if version in registry["policy"]["paused"]:
        return "paused"
    if release.get("bench"):
        return "bench"
    if not versions.at_or_above_floor(version, registry["floor_version"]):
        return "below_floor"
    return None


def _frame_rows(state_dir, hardware_type):
    ctx = {"state_dir": state_dir, "root_state_dir": state_dir, "now": history_db.utc_now_iso()}
    try:
        return firmware_frames.type_rows_for(ctx, hardware_type)
    except _REGISTRY_ERRORS:
        return []


def _confirm_recommend(h, request):
    state_dir = h.args.state_dir
    registry, release = _release_of(state_dir, request.hardware_type, request.version)
    if registry is None:
        return _redirect(h, FLASH_FAILED, hardware_type=request.hardware_type)
    refusal = _promotion_refusal(registry, release, request.version)
    if refusal is not None:
        return _redirect(h, _refusal_key(refusal), hardware_type=request.hardware_type)
    counts = card.install_counts(
        _frame_rows(state_dir, request.hardware_type), request.version)
    critical = request.form.get(card.CRITICAL_FIELD) == card.CRITICAL_ON
    return _page(h, card.confirm_recommend_html(
        request.hardware_type, request.version, card.owner_note(release), critical, counts))


def handle_recommend(h, m):
    request = _request(h)
    if request is None:
        return _invalid(h)
    if not request.confirmed:
        return _confirm_recommend(h, request)
    critical = request.form.get(card.CRITICAL_FIELD) == card.CRITICAL_ON
    _registry, release = _release_of(h.args.state_dir, request.hardware_type, request.version)
    note = card.owner_note(release)
    result = _call(
        firmware_registry.set_recommended, h.args.state_dir, request.version,
        history_db.utc_now_iso(), hardware_type=request.hardware_type,
        summary_en=note, summary_fr=note)
    if result == "recommended" and critical:
        critical = _call(
            firmware_registry.set_critical, h.args.state_dir, request.version, True,
            hardware_type=request.hardware_type) == "critical"
    return _finish(
        h, request, ACTION_RECOMMEND, result, ("recommended",), critical=bool(critical))


def handle_clear(h, m):
    request = _request(h, with_version=False)
    if request is None:
        return _invalid(h)
    result = _call(
        firmware_registry.clear_recommended, h.args.state_dir,
        hardware_type=request.hardware_type)
    if result == "none":
        result = "cleared"
    return _finish(h, request, ACTION_CLEAR, result, ("cleared",))


def handle_pause(h, m):
    request = _request(h)
    if request is None:
        return _invalid(h)
    result = _call(
        firmware_registry.pause_release, h.args.state_dir, request.version,
        history_db.utc_now_iso(), hardware_type=request.hardware_type, by="admin",
        reason="admin")
    return _finish(h, request, ACTION_PAUSE, result, ("paused",))


def _paused_by_breaker(registry, version):
    pause = registry["policy"]["paused"].get(version)
    return pause is not None and pause.get("by") == "breaker"


def _confirm_resume(h, request):
    registry, _release = _release_of(h.args.state_dir, request.hardware_type, request.version)
    if registry is None:
        return _redirect(h, FLASH_FAILED, hardware_type=request.hardware_type)
    if request.version not in registry["policy"]["paused"]:
        return _redirect(h, _flash_key("not_paused"), hardware_type=request.hardware_type)
    return _page(h, card.confirm_resume_html(
        request.hardware_type, request.version, _paused_by_breaker(registry, request.version)))


def handle_resume(h, m):
    request = _request(h)
    if request is None:
        return _invalid(h)
    if not request.confirmed:
        return _confirm_resume(h, request)
    result = _call(
        firmware_registry.resume_release, h.args.state_dir, request.version,
        hardware_type=request.hardware_type)
    return _finish(h, request, ACTION_RESUME, result, ("resumed",))


def handle_critical(h, m):
    request = _request(h)
    if request is None:
        return _invalid(h)
    turn_on = request.form.get(card.CRITICAL_FIELD) == card.CRITICAL_ON
    if turn_on and not request.confirmed:
        return _page(h, card.confirm_critical_html(request.hardware_type, request.version))
    result = _call(
        firmware_registry.set_critical, h.args.state_dir, request.version, turn_on,
        hardware_type=request.hardware_type)
    return _finish(
        h, request, ACTION_CRITICAL, result, ("critical", "not_critical"), critical=turn_on)


def handle_retry(h, m):
    """Give one frame its attempts back on one release. The frame is named by
    its companion id, checked to be a frame of the posted type; its address is
    looked up server-side and never read from the request."""
    request = _request(h)
    if request is None:
        return _invalid(h)
    device = device_scope.find_device(h.args.state_dir, request.form.get(card.FRAME_FIELD))
    if device is None or device.hardware_type != request.hardware_type:
        return _finish(h, request, ACTION_RETRY, "unknown_frame", ())
    result = _call(
        firmware_frames.reset_frame_attempts, h.args.state_dir, device, request.version)
    result = {"none": "no_attempts", "no_frame": "unknown_frame"}.get(result, result)
    return _finish(h, request, ACTION_RETRY, result, ("reset",), frame=device.id)


def handle_page(h, m):
    """The page for the `type` of the address (its first value; an unknown one
    gives the default type, see `card.selected_type`)."""
    state_dir = h.args.state_dir
    requested = parse_qs(m.query or "").get(card.TYPE_QUERY, [None])[0]
    return h._console_page(
        card.PAGE_ROUTE, card.PAGE_TITLE,
        lambda: card.page_html(sections_for(state_dir), requested), scripts=card.PAGE_SCRIPTS)


def sections_for(state_dir):
    """The page's blocks: one per hardware type with releases or frames; a type
    whose document cannot be read is left out. The page shows one at a time."""
    now = history_db.utc_now_iso()
    report = firmware_registry.load_device_report(state_dir)
    types = firmware_registry.relevant_types(state_dir, report)
    sections = []
    for hardware_type in types:
        registry = _call(firmware_registry.load_registry, state_dir, hardware_type)
        if registry is None:
            continue
        view = firmware_registry.update_view(registry, report, now)
        sections.append(card.build_section(
            hardware_type, hardware.get_profile(hardware_type).label,
            registry, view, _frame_rows(state_dir, hardware_type), now,
            release_history.history_for(state_dir, hardware_type)))
    return sections


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(card.PAGE_ROUTE), handle_page, route_types.ADMIN_ONLY),
    route_types.Route(
        "POST", route_types.Exact(card.RECOMMEND_ROUTE), handle_recommend,
        route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.Exact(card.CLEAR_ROUTE), handle_clear,
        route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.Exact(card.PAUSE_ROUTE), handle_pause,
        route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.Exact(card.RESUME_ROUTE), handle_resume,
        route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.Exact(card.CRITICAL_ROUTE), handle_critical,
        route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.Exact(card.RETRY_ROUTE), handle_retry,
        route_types.ADMIN_ONLY, csrf=True),
)
