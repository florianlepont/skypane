# SPDX-License-Identifier: AGPL-3.0-only
"""The pure offer, reconcile and view functions of the firmware release
registry: they read a registry document and a device report passed in as
arguments and return a value. Nothing here opens, reads or writes a file or
reads the clock, so the offer gate, the outcome transitions and the Update
page's view model are testable without a filesystem. `server/firmware/registry.py`
imports every name defined here and re-exports it, so callers keep one import.
"""


def _newest_release_published_at(registry):
    published_ats = [r.get("published_at") for r in registry.get("releases", []) if r.get("published_at")]
    return max(published_ats) if published_ats else None
