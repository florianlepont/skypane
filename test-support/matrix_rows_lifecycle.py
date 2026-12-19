# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix rows for the lifecycle console routes: `ROWS` maps
(method, route template) to a policy kind name from
companion/test_access_matrix.py, `SAMPLES` maps each templated route to a
sample middle segment.
"""

ROWS = {
    ("GET", "/audit"): "admin-only",
    ("GET", "/components"): "admin-only",
    ("GET", "/components/console"): "admin-only",
    ("GET", "/fleet/export/battery-history"): "admin-only",
    ("POST", "/fleet/frames/{}/reactivate"): "admin-only",
    ("POST", "/fleet/frames/{}/reassign"): "admin-only",
    ("POST", "/fleet/frames/{}/retire"): "admin-only",
    ("POST", "/fleet/frames/{}/reset-settings"): "admin-only",
    ("POST", "/fleet/frames/{}/delete-history"): "admin-only",
    ("POST", "/fleet/frames/{}/label"): "admin-only",
    ("POST", "/fleet/frames/{}/calibration-save"): "admin-only",
    ("POST", "/fleet/frames/{}/calibration-clear"): "admin-only",
    ("POST", "/fleet/frames/{}/calibration-start"): "admin-only",
    ("POST", "/fleet/frames/{}/calibration-finish"): "admin-only",
    ("POST", "/fleet/frames/{}/profile"): "admin-only",
    ("GET", "/fleet/pair/{}"): "admin-only",
    ("POST", "/fleet/pair/{}"): "admin-only",
}
SAMPLES = {
    "/fleet/frames/{}/reactivate": "p_00000000",
    "/fleet/frames/{}/reassign": "d_00000000",
    "/fleet/frames/{}/retire": "d_00000000",
    "/fleet/frames/{}/reset-settings": "d_00000000",
    "/fleet/frames/{}/delete-history": "d_00000000",
    "/fleet/frames/{}/label": "d_00000000",
    "/fleet/frames/{}/calibration-save": "d_00000000",
    "/fleet/frames/{}/calibration-clear": "d_00000000",
    "/fleet/frames/{}/calibration-start": "d_00000000",
    "/fleet/frames/{}/calibration-finish": "d_00000000",
    "/fleet/frames/{}/profile": "d_00000000",
    "/fleet/pair/{}": "p_00000000",
}
