# SPDX-License-Identifier: AGPL-3.0-only
"""The one-time codes of the wizard's email step, kept in this process.

One record per welcome token, keyed by a hash of the token (never the
token itself): the address typed on the email page, whether a code was
really mailed to it, when the record was made, when a code was last sent
and how many wrong codes were typed. Records last `TTL_S` seconds, a full
store drops its oldest record, and nothing here is written to disk or a
log. A restart forgets every record; the person then types the address
again.
"""
import dataclasses
import hashlib
import threading
import time

TTL_S = 10 * 60
RESEND_AFTER_S = 30
MAX_ATTEMPTS = 5
CAPACITY = 1000
CODE_LENGTH = 6


@dataclasses.dataclass
class Pending:
    address: str = dataclasses.field(repr=False)
    # True only when a code was asked of Auth0 for this address: an active,
    # never-signed-in account that is not an administrator.
    eligible: bool
    created: float
    sent_at: float
    attempts: int = 0


def _key(token):
    return hashlib.sha256(("welcome-code:" + token).encode("utf-8")).hexdigest()


class CodeStore:
    """The pending records, behind one lock. `clock` returns seconds
    (monotonic), swappable so a test can move it."""

    def __init__(self, clock=time.monotonic, capacity=CAPACITY):
        self.clock = clock
        self._capacity = capacity
        self._lock = threading.Lock()
        self._records = {}

    def _purge(self, now):
        for key in [k for k, r in self._records.items() if now - r.created >= TTL_S]:
            del self._records[key]
        while len(self._records) >= self._capacity:
            oldest = min(self._records, key=lambda k: self._records[k].created)
            del self._records[oldest]

    def begin(self, token, address, eligible):
        """A fresh record for `token`, replacing any earlier one."""
        with self._lock:
            now = self.clock()
            self._records.pop(_key(token), None)
            self._purge(now)
            record = Pending(address, eligible, now, now)
            self._records[_key(token)] = record
            return dataclasses.replace(record)

    def get(self, token):
        """A copy of the live record of `token`, or None (also once expired)."""
        with self._lock:
            record = self._records.get(_key(token))
            if record is None:
                return None
            if self.clock() - record.created >= TTL_S:
                del self._records[_key(token)]
                return None
            return dataclasses.replace(record)

    def drop(self, token):
        with self._lock:
            self._records.pop(_key(token), None)

    def wrong_code(self, token):
        """Count one wrong code; True while more tries remain, False once
        the record is gone (expired, or the last try spent)."""
        with self._lock:
            record = self._records.get(_key(token))
            if record is None or self.clock() - record.created >= TTL_S:
                self._records.pop(_key(token), None)
                return False
            record.attempts += 1
            if record.attempts >= MAX_ATTEMPTS:
                del self._records[_key(token)]
                return False
            return True

    def claim_resend(self, token):
        """The record when a new code may go out now (the last one left more
        than `RESEND_AFTER_S` ago), marking it sent; None otherwise."""
        with self._lock:
            record = self._records.get(_key(token))
            now = self.clock()
            if record is None or now - record.created >= TTL_S:
                return None
            if now - record.sent_at <= RESEND_AFTER_S:
                return None
            record.sent_at = now
            return dataclasses.replace(record)

    def reset(self):
        with self._lock:
            self._records.clear()


STORE = CodeStore()


def clean_code(raw):
    """The typed code without spaces, or "" when it is not six digits."""
    code = "".join(raw.split()) if isinstance(raw, str) else ""
    return code if len(code) == CODE_LENGTH and code.isascii() and code.isdigit() else ""
