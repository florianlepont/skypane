# SPDX-License-Identifier: AGPL-3.0-only
"""The pictures of the frame's Wi-Fi setup screen that the "Change Wi-Fi"
dialog serves are what the frame draws today: each served preview has the
same pixels as a fresh render of the setup screen."""
import io

import pytest
from PIL import Image

from companion import static_files
from companion_app_server import get
from scripts import render_wifi_setup_previews as previews


@pytest.fixture(scope="module")
def server(module_app_server_factory):
    return module_app_server_factory()


@pytest.mark.parametrize("lang", previews.LANGS)
@pytest.mark.parametrize("orientation", sorted(previews.SHAPES))
def test_the_served_preview_matches_a_fresh_render(server, orientation, lang):
    status, _headers, body = get(
        server, static_files.wifi_setup_preview_route(orientation == "landscape", lang))
    assert status == 200
    served = Image.open(io.BytesIO(body)).convert("RGB")
    panel, out = previews.SHAPES[orientation]
    fresh = previews.preview(panel, out, lang).convert("RGB")
    assert served.size == fresh.size
    assert served.tobytes() == fresh.tobytes()
