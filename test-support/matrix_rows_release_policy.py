# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix rows for the release policy routes: `ROWS` maps (method,
route) to a policy kind name from companion/test_access_matrix.py, `SAMPLES`
maps each templated route to a sample middle segment (none here).
"""

ROWS = {
    ("GET", "/console/versions"): "admin-only",
    ("POST", "/update/recommend"): "admin-only",
    ("POST", "/update/recommend/clear"): "admin-only",
    ("POST", "/update/pause"): "admin-only",
    ("POST", "/update/resume"): "admin-only",
    ("POST", "/update/critical"): "admin-only",
    ("POST", "/update/retry"): "admin-only",
}
SAMPLES = {}
