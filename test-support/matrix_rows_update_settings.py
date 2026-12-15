# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix rows for a frame's Frame settings page, its Updates actions
and its Change Wi-Fi request: `ROWS` maps (method, route
template) to a policy kind name from companion/test_access_matrix.py,
`SAMPLES` maps each templated route to a sample middle segment.

The page, the retired Update page address that redirects to it and the three
update actions and the two Change Wi-Fi actions are for the frame's owner, a co-manager of it and an
administrator, and act on the frame named in the address.
"""

ROWS = {
    ("GET", "/frame-settings"): "owner-device",
    ("GET", "/update-settings"): "owner-device",
    ("POST", "/update-settings/mode"): "owner-device",
    ("POST", "/update-settings/accept"): "owner-device",
    ("POST", "/update-settings/cancel"): "owner-device",
    ("POST", "/wifi-change"): "owner-device",
    ("POST", "/wifi-change/cancel"): "owner-device",
    ("POST", "/wifi-change/ack"): "owner-device",
}
SAMPLES = {}
