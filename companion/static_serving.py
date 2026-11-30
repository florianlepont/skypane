# SPDX-License-Identifier: AGPL-3.0-only
"""Static file, gallery, runway and illustration image serving, packaged as a
`StaticMixin` that `Handler` inherits, like `PreviewImagesMixin`.

Never imports `companion.app`. The handler provides `send_html()`,
`send_bytes()`, `send_response()`, `send_header()`, `end_headers()`,
`_send_hardening_headers()`, `_not_found_page()`, `headers`, `path` and
`wfile`.
"""
import os
from typing import Any
from urllib.parse import urlsplit

from companion import device_scope, illustration_normalize, post_actions, static_files, theme_preview
from companion.page_context import GALLERY_DIRNAME, _runway_image_path
from companion.static_files import not_modified as _not_modified, static_entry as _static_entry
from server import device_config
from server.plane import illustrations


def gallery_bytes(state_dir, requested):
    """Return the named gallery file's bytes only when `requested` is an
    exact match against a real `os.scandir()` listing of the gallery
    directory — the requested name is never joined onto a filesystem
    path; an unmatched, traversal-shaped, or otherwise unknown name
    returns None.
    """
    gallery_dir = os.path.join(state_dir, GALLERY_DIRNAME)
    try:
        for entry in os.scandir(gallery_dir):
            if entry.is_file() and entry.name == requested:
                with open(entry.path, "rb") as fh:
                    return fh.read()
    except OSError:
        return None
    return None


class StaticMixin:
    # Supplied by the request handler this mixin is combined with.
    headers: Any
    path: str
    wfile: Any
    send_response: Any
    send_header: Any
    end_headers: Any
    send_html: Any
    send_bytes: Any
    _send_hardening_headers: Any
    _not_found_page: Any

    def _serve_static(self, abs_path, content_type, cache_control):
        """Shared body behind `_serve_static_route()` and
        `_serve_runway_image()`: an in-memory, read-once-per-process
        cache (`_static_entry()`), RFC 9110 conditional evaluation
        (`_not_modified()`), and a bodiless 304 on a match. `cache_control`
        is sent verbatim on both a 200 and a 304, so a caller's own policy
        (shared pre-auth vs. private) never depends on which status this
        particular request happens to get.
        """
        try:
            entry = _static_entry(abs_path)
        except OSError:
            return self.send_html(404, self._not_found_page())
        if _not_modified(self.headers, entry.etag, entry.mtime_s):
            self.send_response(304)
            self.send_header("ETag", entry.etag)
            self.send_header("Last-Modified", entry.last_modified)
            self.send_header("Cache-Control", cache_control)
            self._send_hardening_headers()
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(entry.payload)))
        self.send_header("ETag", entry.etag)
        self.send_header("Last-Modified", entry.last_modified)
        self.send_header("Cache-Control", cache_control)
        self._send_hardening_headers()
        self.end_headers()
        self.wfile.write(entry.payload)

    def _serve_static_route(self, route):
        """Look up `route` in the static allowlist (companion/static_files.py's
        STATIC_ROUTES) and serve it through `_serve_static()` above.
        `route` is always a value already matched by an exact dict-key
        lookup (companion/routes.py's ROUTES table), never a
        client-supplied path segment, so this has no path-traversal
        surface. No catch-all /static/ handler: a new script needs its
        own STATIC_ROUTES entry and route-table row.
        """
        asset = static_files.STATIC_ROUTES[route]
        cache_control = static_files.cache_control_for(
            route, urlsplit(self.path).query, asset.cache_control)
        return self._serve_static(asset.path, asset.content_type, cache_control)

    def _serve_gallery_image(self, device, requested):
        payload = gallery_bytes(device.state_dir, requested)
        if payload is None:
            return self.send_html(404, self._not_found_page())
        # A frame with a mat window shows only the part the mat leaves visible:
        # the strips that fill the hidden edges of the stored image are cut off.
        payload = theme_preview.visible_part_png(payload, device_scope.profile_for(device))
        # This route sits behind the access gate in _dispatch(), so it
        # deliberately relies on send_bytes()'s non-shared (private)
        # default rather than opting into shared cacheability.
        return self.send_bytes(200, "image/png", payload, cache_seconds=3600)

    def _serve_runway_image(self, runway_id):
        # Membership test first (validate-then-join): an unknown id and
        # an unreadable file return the same 404, leaking nothing about
        # the filesystem.
        if runway_id not in device_config.RUNWAY_IDS:
            return self.send_html(404, self._not_found_page())
        path = _runway_image_path(runway_id)
        # Policy unchanged (private, max-age=300; this route sits behind
        # the access gate in _dispatch(), so the conditional path
        # below is only ever reached post-auth) — it now also gains an
        # ETag/Last-Modified and in-memory bytes via _serve_static().
        return self._serve_static(path, "image/png", "private, max-age=300")

    def _serve_illustration_image(self, device, key):
        # Membership test first (validate-then-join, same shape as
        # _serve_runway_image()). The set is a per-request union of
        # vendored and server-persisted manual keys, computed fresh.
        filename = key + ".png"
        if not post_actions.illustration_filename_known(filename, device.state_dir):
            return self.send_html(404, self._not_found_page())
        # An overridden key's bytes may have originated as a user
        # upload, but this route only ever decodes bytes this server's
        # own Pillow re-encoded in _handle_illustration_replace() —
        # never a client's raw upload.
        path = illustrations.resolved_illustration_path(key, device.state_dir)
        if path is None:
            return self.send_html(404, self._not_found_page())
        # lru_cache'd per path+mtime, so a replaced asset is picked up
        # on the very next request, not left stale.
        try:
            payload, content_type, seconds = illustration_normalize.served_illustration(
                path, urlsplit(self.path).query)
        except Exception:
            # Any decode failure degrades to the same 404, never a 500.
            return self.send_html(404, self._not_found_page())
        return self.send_bytes(200, content_type, payload, cache_seconds=seconds)
