# SPDX-License-Identifier: AGPL-3.0-only
"""Admin console routes for resetting a frame that is already prepared or
registered: the verdict on the chip that is plugged in and the commit that
replaces the frame's stored secret once the new one was written and checked with the chip's MD5.

Security invariants:
- Every route is administrator-only and both POSTs carry the anti-forgery
  token. A plain user and an anonymous caller never reach a handler.
- The enrolment secret never reaches the server: the commit carries only the
  SHA-256 of its hex text. Each POST reads a fixed list of field names and
  refuses any other name before a value is looked at.
- These commit routes are the only callers of the operation's replace mode.
  The preparation routes cannot replace a frame, and this one cannot register
  a frame the fleet does not already hold: the operation refuses a replace
  over an unknown address.
- Whether a chip may be reset is decided here before any write and again
  inside the commit transaction. The live frame (by its device row and by the
  live-address record), a retired frame, a frame the fleet does not know and a
  registered frame of another hardware type are refused, and a database that
  cannot be read answers 503 so that nothing is authorised.
- A reset of a registered frame takes it off its owner's account and gives it
  a new secret; the audit row records the detachment and never a secret.
- Refused attempts are counted per session and overall by a throttle of
  their own; a locked caller is answered 429 before the database is opened.
  An expected verdict (a pending frame, or a registered frame of the chosen
  type) is never counted, so resetting several frames in a row never locks.
- Handler answers are fixed strings: no request field or exception text is
  formatted into a response or a log line.
"""
from companion import audit, page_policy, route_types
from companion.console import prepare as console_prepare
from companion.pages import prepare_page, reset_page
from companion.ui import base as ui_base
from server import companion_origin, fleet_ops

RESET_PATH = reset_page.RESET_ROUTE
CHECK_PATH = RESET_PATH + "/check"
COMMIT_PATH = RESET_PATH + "/commit"

# The only field names each POST reads. They are the prepare lists: a reset
# keeps the pack record of the frame.
CHECK_FIELDS = console_prepare.CHECK_FIELDS
COMMIT_REQUIRED = console_prepare.COMMIT_REQUIRED
COMMIT_FIELDS = console_prepare.COMMIT_FIELDS

THROTTLE = console_prepare.RefusalThrottle(
    console_prepare.SESSION_LIMIT, console_prepare.SESSION_LOCKOUT_S,
    console_prepare.GLOBAL_LIMIT, console_prepare.GLOBAL_LOCKOUT_S)

Answer = console_prepare.Answer


def _check_answer(h):
    parsed = console_prepare.parse_request(h, console_prepare.FRAME_FIELDS, CHECK_FIELDS)
    if isinstance(parsed, Answer):
        return parsed
    verdict = console_prepare.in_fleet(h, lambda conn: fleet_ops.prepare_verdict(
        conn, h.args.state_dir, parsed.mac, parsed.hardware_type))
    return Answer(200, {
        "verdict": verdict.verdict, "reset_allowed": verdict.replace_allowed,
        "api_base": console_prepare.device_api_base(),
        "companion_origin": companion_origin.origin()}, not verdict.replace_allowed)


def _commit_answer(h):
    parsed = console_prepare.parse_request(h, COMMIT_REQUIRED, COMMIT_FIELDS)
    if isinstance(parsed, Answer):
        return parsed
    hashes = console_prepare.commit_hashes(parsed.form)
    if hashes is None:
        return Answer(400, console_prepare.INVALID, True)
    secret, claim = hashes
    actor = audit.actor_for(h)

    def commit(conn):
        done = fleet_ops.prepare_commit(
            conn, h.args.state_dir, parsed.mac, parsed.hardware_type, parsed.release,
            secret, actor, replace=True, claim_sha256=claim)
        return (done, fleet_ops.prepared_record(conn, done.label_id),
                console_prepare.frame_id_for(conn, parsed.mac))

    done, record, frame_id = console_prepare.in_fleet(h, commit)
    return Answer(200, {
        "label_id": done.label_id, "state": fleet_ops.CONTACT_WAITING, "mode": done.mode,
        "frame_id": frame_id,
        "pack_mah": None if record is None else record.pack_nominal_mah})


def handle_page(h, m):
    from companion.console import routes as console_routes
    view = console_prepare.flow_view(h, CHECK_PATH, COMMIT_PATH)
    return h._console_page(
        console_routes.FLEET_ROUTE, reset_page.TITLE,
        lambda: reset_page.render(view), reset_page.PURPOSE,
        scripts=(ui_base.FRAME_PREP_BOOT_SCRIPT_SRC,) if prepare_page.interactive(view)
        else (),
        policy=page_policy.PREPARE_PAGE_POLICY)


def handle_check(h, m):
    return console_prepare.serve(h, lambda: _check_answer(h), THROTTLE)


def handle_commit(h, m):
    return console_prepare.serve(h, lambda: _commit_answer(h), THROTTLE)


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(RESET_PATH), handle_page, route_types.ADMIN_ONLY),
    route_types.Route(
        "POST", route_types.Exact(CHECK_PATH), handle_check, route_types.ADMIN_ONLY,
        csrf=True),
    route_types.Route(
        "POST", route_types.Exact(COMMIT_PATH), handle_commit, route_types.ADMIN_ONLY,
        csrf=True),
)
