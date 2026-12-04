# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix rows for the owner Update page: `ROWS` maps (method, route
template) to a policy kind name from companion/test_access_matrix.py,
`SAMPLES` maps each templated route to a sample middle segment.

The page and its two actions are for the frame's owner, a co-manager of it and
an administrator, and act on the frame named in the address.
"""

ROWS = {
    ("GET", "/update-settings"): "owner-device",
    ("POST", "/update-settings/mode"): "owner-device",
    ("POST", "/update-settings/accept"): "owner-device",
}
SAMPLES = {}
