# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix row for the frame-data disclosure page: `ROWS` maps
(method, route template) to a policy kind name from
companion/test_access_matrix.py, `SAMPLES` maps each templated route to a
sample middle segment.
"""

ROWS = {
    # Any signed-in person reads what a frame reports; anonymous goes to sign-in.
    ("GET", "/frame-data"): "signed-in",
}
SAMPLES = {}
