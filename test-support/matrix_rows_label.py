# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix rows for the frame label route: `ROWS` maps (method, route
template) to a policy kind name from companion/test_access_matrix.py,
`SAMPLES` maps each templated route to a sample middle segment.
"""

ROWS = {
    ("GET", "/fleet/prepare/label/{}"): "admin-only",
}
SAMPLES = {
    "/fleet/prepare/label/{}": "00000000-0000-4000-8000-000000000000",
}
