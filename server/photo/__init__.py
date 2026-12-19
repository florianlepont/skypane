# SPDX-License-Identifier: AGPL-3.0-only
"""Owner photos for the six-colour panel: ingest (`ingest`) turns an
uploaded photo into a clean stored copy, and later modules render it for a
frame. This package is separate from the plane renderer and must never
import `server.plane`, so a photo change can never move a plane pixel."""
