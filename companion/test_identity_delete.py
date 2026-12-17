# SPDX-License-Identifier: AGPL-3.0-only
"""After a local account deletion: the Auth0 user behind an account that
signed in is deleted by its subject, and the one an invitation created for
an account that never signed in is found by address and deleted too; a
failure leaves one audit row without the address. No real network is used.
"""
import json

import pytest

from companion import auth0_management as mgmt
from companion import identity_delete
from fake_auth0 import FakeAuth0
from server import account_deletion, fleet_db

MGMT_ID = "mgmt-client-id"
MGMT_SECRET = "mgmt-secret-placeholder-value"
CONNECTION = "test-db-connection"
CONNECTION_ID = "con_testplaceholder1"
RESULT_URL = "https://companion.example.test/login"
EMAIL = "invited@example.test"


@pytest.fixture
def fake(monkeypatch):
    server = FakeAuth0("web-client", "web-secret", "http://127.0.0.1/callback")
    server.start()
    server.enable_management(MGMT_ID, MGMT_SECRET, CONNECTION, CONNECTION_ID,
                             scopes=("create:users", "create:user_tickets",
                                     "delete:users", "read:users"))
    for key, value in server.mgmt_env().items():
        monkeypatch.setenv(key, value)
    yield server
    server.stop()


def _never_signed_in(user_id=7):
    return account_deletion.DeletionResult(user_id, EMAIL, None, None, (), 0)


def _audit(state_dir):
    conn = fleet_db.connect(state_dir)
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM audit_log WHERE action = 'user.identity_delete'")]
    finally:
        conn.close()


def test_the_invited_user_of_an_account_that_never_signed_in_is_deleted(fake, tmp_path):
    assert mgmt.create_invitation(
        fake.mgmt_env(), EMAIL, RESULT_URL,
        mgmt.FIRST_TICKET_TTL_SECONDS).ok
    identity_delete.delete_identity(str(tmp_path), _never_signed_in())
    assert EMAIL not in fake.mgmt.users
    assert _audit(str(tmp_path)) == []


def test_a_missing_read_permission_is_audited_without_the_address(fake, tmp_path):
    fake.mgmt.scopes = ("create:users", "create:user_tickets", "delete:users")
    identity_delete.delete_identity(str(tmp_path), _never_signed_in())
    rows = _audit(str(tmp_path))
    assert [(r["outcome"], json.loads(r["detail"])) for r in rows] == [
        ("failed", {"reason": mgmt.REASON_FORBIDDEN})]
    assert EMAIL not in json.dumps(rows)
