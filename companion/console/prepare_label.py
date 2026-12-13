# SPDX-License-Identifier: AGPL-3.0-only
"""Admin console route for a prepared frame's identity label: one GET page the
administrator prints with the browser's print command.

Security invariants:
- Administrator-only and read-only. The page never issues, reads or prints a
  pairing code, and the frame is found by its random label id alone.
- The label id is a lower-case canonical UUID; any other text, and any id no
  frame holds, gets the shared 404 page.
- The address in the QR and the printed address come from the configured
  public origin (`oidc.public_origin`), never from the request's Host or a
  forwarded-host header. With no origin configured the answer is 503 and no
  QR is drawn.
- The page is built from the label id, the hardware type's name, the frame's
  MAC address (printed on the sticker so the frame can be told apart before it
  is powered; the page is administrator-only) and that origin only: no secret,
  hash, frame name or owner.
"""
import sqlite3
import uuid

from companion import oidc, route_types
from companion.console import pairing, prepare
from companion.pages import prepare_label_page
from server import fleet_db, fleet_ops, hardware

LABEL_PREFIX = prepare.PREPARE_PATH + "/label/"


def _label_id(text):
    """`text` when it is a lower-case canonical UUID, else None."""
    try:
        return text if str(uuid.UUID(text)) == text else None
    except ValueError:
        return None


def _record(h, label_id):
    return prepare.in_fleet(h, lambda conn: fleet_ops.label_target(conn, label_id))


def _type_name(hardware_type):
    profile = hardware.REGISTRY.get(hardware_type)
    return profile.label if profile is not None else hardware_type


def _page(h, body_html, status=200):
    # Imported on use: the route aggregator imports this module.
    from companion.console import routes as console_routes
    return h._console_page(
        console_routes.FLEET_ROUTE, prepare_label_page.TITLE, body_html,
        prepare_label_page.PURPOSE, status=status, splash=False)


def handle_label(h, m):
    label_id = _label_id(m.captured)
    record = None
    if label_id is not None:
        try:
            record = _record(h, label_id)
        except (sqlite3.Error, fleet_db.FleetDbError):
            return _page(h, prepare_label_page.unavailable_html, 503)
    if record is None:
        return h.send_html(404, h._not_found_page())
    origin = oidc.public_origin()
    if origin is None:
        return _page(h, prepare_label_page.unavailable_html, 503)
    # Built once the request language is known, so the text follows it.
    return _page(h, lambda: prepare_label_page.render_body(prepare_label_page.label_html(
        record.label_id, _type_name(record.hardware_type), record.mac,
        origin + pairing.PAIR_FRAME_PATH, origin)))


ROUTES = (
    route_types.Route(
        "GET", route_types.PrefixSuffix(LABEL_PREFIX, ""), handle_label,
        route_types.ADMIN_ONLY),
)
