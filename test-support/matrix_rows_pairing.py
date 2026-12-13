# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix rows for the pairing console routes: `ROWS` maps
(method, route template) to a policy kind name from
companion/test_access_matrix.py, `SAMPLES` maps each templated route to a
sample middle segment.
"""

ROWS = {
    ("GET", "/fleet"): "admin-only",
    ("POST", "/fleet/register"): "admin-only",
    ("GET", "/fleet/prepare"): "admin-only",
    ("GET", "/fleet/prepare/manifest"): "admin-only",
    ("GET", "/fleet/prepare/files/{}.bin"): "admin-only",
    ("POST", "/fleet/prepare/check"): "admin-only",
    ("POST", "/fleet/prepare/commit"): "admin-only",
    ("GET", "/fleet/prepare/status/{}"): "admin-only",
    ("POST", "/fleet/prepare/selftest"): "admin-only",
    ("GET", "/fleet/prepare/calibration/{}"): "admin-only",
    ("POST", "/fleet/prepare/calibration"): "admin-only",
    ("GET", "/fleet/reset"): "admin-only",
    ("POST", "/fleet/reset/check"): "admin-only",
    ("POST", "/fleet/reset/commit"): "admin-only",
    # The user-scope claim: any signed-in person pairs a frame for themselves.
    ("GET", "/pair-frame"): "signed-in",
    ("POST", "/pair-frame"): "signed-in",
}
SAMPLES = {
    "/fleet/prepare/files/{}.bin": "0" * 64,
    "/fleet/prepare/status/{}": "00000000-0000-4000-8000-000000000000",
    "/fleet/prepare/calibration/{}": "00000000-0000-4000-8000-000000000000",
}
