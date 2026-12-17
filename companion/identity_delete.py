# SPDX-License-Identifier: AGPL-3.0-only
"""Delete the Auth0 sign-in identity of an account SkyPane has just deleted.

Shared by the personal app and the Console; called after the local deletion
committed, so an Auth0 failure cannot undo it.

Security invariants:
- A failure is audited as `user.identity_delete` failed, with the reason
  only: never the address, the issuer or the subject. The row's actor is the
  redacted label of the deleted person and carries no network address.
"""
import os
import sqlite3

from companion import auth0_management
from server import fleet_db

ACTION_IDENTITY_DELETE = "user.identity_delete"
_STORE_ERRORS = (sqlite3.Error, fleet_db.FleetDbError, OSError)


def delete_identity(state_dir, result):
    """Delete the Auth0 user behind the deleted account; audit a failure.

    An account that never signed in has no stored identity, but its
    invitation created an Auth0 user: that one is found by its address."""
    if not result.iss and not result.sub:
        outcome = auth0_management.delete_invited_user(os.environ, result.email)
    else:
        outcome = auth0_management.delete_user(os.environ, result.iss, result.sub)
    if outcome.ok:
        return
    # The person is gone: the row names them as the redacted label, never by
    # address, and keeps no network address either.
    actor = fleet_db.AuditActor(None, fleet_db.DELETED_USER_LABEL % result.user_id, None)
    try:
        conn = fleet_db.connect(state_dir)
        try:
            with fleet_db.transaction(conn):
                fleet_db.audit_append(
                    conn, actor, ACTION_IDENTITY_DELETE, "user", str(result.user_id),
                    "failed", {"reason": outcome.reason})
        finally:
            conn.close()
    except _STORE_ERRORS:
        pass
