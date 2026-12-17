# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix rows for the Console feedback routes: `ROWS` maps
(method, route template) to a policy kind name from
companion/test_access_matrix.py, `SAMPLES` maps each templated route to a
sample middle segment.

Every route is administrator-only: a plain user, an owner and a co-manager
get the unknown-path 404.
"""

ROWS = {
    ("GET", "/console/feedback"): "admin-only",
    ("GET", "/console/feedback/{}"): "admin-only",
    ("POST", "/console/feedback/{}/done"): "admin-only",
    ("POST", "/console/feedback/{}/unread"): "admin-only",
    ("POST", "/console/feedback/{}/reopen"): "admin-only",
}
SAMPLES = {
    "/console/feedback/{}": "1",
    "/console/feedback/{}/done": "1",
    "/console/feedback/{}/unread": "1",
    "/console/feedback/{}/reopen": "1",
}
