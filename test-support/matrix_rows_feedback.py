# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix rows for the tester feedback routes on Home: `ROWS` maps
(method, route template) to a policy kind name from
companion/test_access_matrix.py.

Sending feedback and dismissing the invitation pass the owner-device gate
(owner, co-manager and administrator); the handlers then refuse anyone who
neither owns nor co-manages the frame, administrators included.
"""

ROWS = {
    ("POST", "/feedback"): "owner-device",
    ("POST", "/feedback/dismiss"): "owner-device",
}
SAMPLES = {}
