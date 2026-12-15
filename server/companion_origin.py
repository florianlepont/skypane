# SPDX-License-Identifier: AGPL-3.0-only
"""The companion's public origin, for addresses the server draws on a panel.

Read from the same configuration as the companion's own sign-in redirect:
`SKYPANE_COMPANION_PUBLIC_URL` (an https origin), else https over
`SKYPANE_COMPANION_HOST`. Configuration only, never a request header, so a
forged Host can never change an address drawn on a frame. None when neither
is set or usable: the caller then draws no address at all.
"""
from __future__ import annotations

import os
import re
import urllib.parse
from collections.abc import Mapping

ENV_PUBLIC_URL = "SKYPANE_COMPANION_PUBLIC_URL"
ENV_HOST = "SKYPANE_COMPANION_HOST"
_HOST_RE = re.compile(r"[A-Za-z0-9.-]+(:[0-9]{1,5})?\Z")


def origin(environ: Mapping[str, str] | None = None) -> str | None:
    """"https://host[:port]" of the companion, or None."""
    environ = os.environ if environ is None else environ
    url = (environ.get(ENV_PUBLIC_URL) or "").strip().rstrip("/")
    if not url:
        host = (environ.get(ENV_HOST) or "").strip()
        url = "https://" + host if host else ""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.path or parts.query or parts.fragment:
        return None
    if not _HOST_RE.fullmatch(parts.netloc):
        return None
    return "https://" + parts.netloc
