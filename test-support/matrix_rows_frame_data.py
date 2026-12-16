# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix row for the frame-data disclosure page: `ROWS` maps
(method, route template) to a policy kind name from
companion/test_access_matrix.py, `SAMPLES` maps each templated route to a
sample middle segment.
"""

ROWS = {
    # Anyone reads what a frame reports, signed in or not: the wizard and the
    # frame label link here before the person has an account.
    ("GET", "/frame-data"): "public",
}
SAMPLES = {}
