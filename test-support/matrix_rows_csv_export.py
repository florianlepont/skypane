# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix rows for the Console CSV downloads: `ROWS` maps (method,
route) to a policy kind name from companion/test_access_matrix.py; neither
route is templated, so `SAMPLES` is empty.

Both downloads are administrator-only: a plain user, an owner and a
co-manager get the unknown-path 404.
"""

ROWS = {
    ("GET", "/fleet/export/health.csv"): "admin-only",
    ("GET", "/console/export/feedback.csv"): "admin-only",
}
SAMPLES: dict[str, str] = {}
