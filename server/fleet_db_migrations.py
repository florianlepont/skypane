# SPDX-License-Identifier: AGPL-3.0-only
"""The fleet.db schema steps, their report details and the step table the
shared migration mechanism (`server.sqlite_migrations`) runs.

Leaf module: standard library plus `server.sqlite_migrations`. It must never
import `server.fleet_db`, which imports it and re-exports every name here.
"""
from __future__ import annotations

import sqlite3


def _count_rows(conn: sqlite3.Connection, table: str) -> int:
    # `table` is one of two fixed names from this module, never input.
    return int(conn.execute("SELECT COUNT(*) FROM " + table).fetchone()[0])
