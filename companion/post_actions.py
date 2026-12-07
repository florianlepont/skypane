# SPDX-License-Identifier: AGPL-3.0-only
"""The settings-action POST handlers moved out of `companion/app.py`'s
`Handler`: illustration replace, the two-step manual-resolution flow,
the colour-rules add/delete pair, and the calendar connect/disconnect
pair. Packaged as a `SettingsActionsMixin`
`Handler` inherits (`Handler(SettingsActionsMixin, BaseHTTPRequestHandler)`)
so every method keeps its historical name and `companion/routes.py`'s
`ROUTES` table keeps resolving it unchanged.

Every handler takes the request's `Device` explicitly and reads and writes
only `device.state_dir`; none consults a global state directory. Redirect
targets go through `device_scope.scoped()` so they stay under the device's
URL prefix. The calendar-connect route serialises its sync against other
companion threads with the in-process per-device lock
(`device_scope.poll_lock_for`); that lock does not exclude the poll
process, and the rules file's read-modify-write is serialised by the
cross-process `calendar_rules.lock`.

Never imports `companion.app` (that would be a cycle — app.py imports
this module).
"""
import io
import os
import tempfile
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from PIL import Image

from companion import (
    airline_actions, airline_display, artwork_airline, device_scope, layout, request_body,
    upload_form)
from companion.flash import (
    FLASH_KEY_CALENDAR_CONNECT_FAILED,
    FLASH_KEY_CALENDAR_CONNECT_INVALID,
    FLASH_KEY_CALENDAR_CONNECT_OK,
    FLASH_KEY_CALENDAR_DISCONNECTED,
    FLASH_KEY_CALENDAR_SYNC_DEFERRED,
    FLASH_KEY_CALENDAR_SYNC_FAILED,
    FLASH_KEY_ARTWORK_TYPE_INVALID,
    FLASH_KEY_DEFAULT_TYPE_FAILED,
    FLASH_KEY_ILLUSTRATION_REJECTED,
    FLASH_KEY_ILLUSTRATION_REPLACE_FAILED,
    FLASH_KEY_ILLUSTRATION_NOT_PNG,
    FLASH_KEY_ILLUSTRATION_NOT_TRANSPARENT,
    FLASH_KEY_ILLUSTRATION_TOO_LARGE,
    FLASH_KEY_ILLUSTRATION_TOO_SMALL,
    FLASH_KEY_ILLUSTRATION_REPLACED,
    FLASH_KEY_MANUAL_DELETE_FAILED,
    FLASH_KEY_MANUAL_NAME_EMPTY,
    FLASH_KEY_MANUAL_NAME_RESERVED,
    FLASH_KEY_MANUAL_NAME_TOO_LONG,
    FLASH_KEY_MANUAL_NAME_UNUSABLE,
    FLASH_KEY_MANUAL_PREFIX_STALE,
    FLASH_KEY_MANUAL_REGISTRY_FULL,
    FLASH_KEY_MANUAL_RESOLVED,
    FLASH_KEY_MANUAL_SAVE_FAILED,
    FLASH_KEY_QUICK_FAILED,
    FLASH_KEY_QUIET_OFF,
    FLASH_KEY_QUIET_WINDOW_SAVED,
    FLASH_KEY_RENAME_FULL,
    FLASH_KEY_RENAME_TAKEN,
    FLASH_KEY_RENAME_RESET,
    FLASH_KEY_RENAME_SAVE_FAILED,
    FLASH_KEY_RENAME_STALE,
    FLASH_KEY_RENAMED,
    FLASH_KEY_RULE_ADDED,
    FLASH_KEY_RULE_DELETE_FAILED,
    FLASH_KEY_RULE_DELETED,
    FLASH_KEY_RULE_REGISTRY_FULL,
    FLASH_KEY_RULE_REPLACED,
    FLASH_KEY_RULE_SAVE_FAILED,
)
from companion import page_context, resolve_dialog
from companion.pages import airline_sheet, airlines_page, config_page, home_page
from companion.settings import form_post
from companion.pages.airlines_page import unresolved_row_for_prefix
from server import atomic_io, device_config
from server.plane import (
    airline_default_types, airline_suggest, calendar_rules, colour_rules, enrich, illustrations,
    manual_resolutions, name_overrides,
)
import server.poll_cycle as poll_cycle

# Bounds peak memory per upload to a few MB. Enforced by the caller
# (SettingsActionsMixin._read_upload_body() on companion/app.py's
# Handler), not by parse_single_uploaded_file(). companion/app.py
# rebinds this under its historical name — companion/pages/airlines_page.py
# also imports it from there lazily.
MAX_ILLUSTRATION_UPLOAD_BYTES = upload_form.MAX_UPLOAD_BYTES
ARTWORK_QUERY_PARAM = artwork_airline.QUERY_PARAM
DEFAULT_TYPE_QUERY_PARAM = airlines_page.DEFAULT_TYPE_QUERY_PARAM
_REFUSAL_FLASH = {
    illustrations.PROBLEM_NOT_PNG: FLASH_KEY_ILLUSTRATION_NOT_PNG,
    illustrations.PROBLEM_TOO_LARGE: FLASH_KEY_ILLUSTRATION_TOO_LARGE,
    illustrations.PROBLEM_TOO_SMALL: FLASH_KEY_ILLUSTRATION_TOO_SMALL,
    illustrations.PROBLEM_NOT_TRANSPARENT: FLASH_KEY_ILLUSTRATION_NOT_TRANSPARENT,
}


def _illustration_filenames(state_dir=None):
    """The known-safe membership set for validating a requested
    illustration key before any filesystem path is constructed: the
    fixed vendored list, unioned with resolved `manual_resolutions.json`
    entries. The manual half comes from a prior, already-durable
    request, never the current one. Recomputed per call, never cached,
    since that manual state is mutable.
    """
    filenames = set(illustrations.target_filenames())
    for _prefix, name in enrich.names_without_artwork():
        key = manual_resolutions.illustration_key_for_name(name)
        if key:
            filenames.add(key + ".png")
    if state_dir:
        for entry in manual_resolutions.load_manual_resolutions(state_dir).values():
            key = manual_resolutions.illustration_key_for_name(entry["airline_name"])
            if key:
                filenames.add(key + ".png")
        filenames |= _renamed_illustration_filenames(state_dir)
    return frozenset(filenames)


def _record_resolution(handler, state_dir, key, default_type, suggestion=""):
    """The side effects of naming an airline: the optional default aircraft
    type chosen in the same row, and the audit row, which says when the name
    came from a suggestion (`accepted`) or started from one (`edited`).
    Returns whether the chosen default type was refused (no picture for it)."""
    if not key:
        return
    chosen = airline_default_types.normalise_code(default_type)
    refused = bool(chosen) and airline_default_types.set_default_type(
        state_dir, key, chosen) != airline_default_types.SET_OK
    detail = {"type": chosen} if chosen else {}
    if suggestion:
        detail["suggestion"] = suggestion
    airline_actions.record(handler, airline_actions.ACTION_RESOLVE, key, detail or None)
    return refused


def _make_first_type_the_default(handler, state_dir, key, code):
    """After a picture was stored under `key` for the aircraft type `code`:
    an airline with no default type gets this type as its default, through
    `set_default_type` (so the livery rule holds), fleet-wide, audited like the
    other default-type changes. An airline that already has an effective
    default type (a stored one with a picture, or the airframe of its legacy
    picture) keeps it.
    Returns False only when a default was to be set and was refused."""
    airline_key = artwork_airline.base_key(key)
    if illustrations.effective_default_type(airline_key, state_dir):
        return True
    if airline_default_types.set_default_type(
            state_dir, airline_key, code, livery_key=key) != airline_default_types.SET_OK:
        return False
    airline_actions.record(
        handler, airline_actions.ACTION_DEFAULT_TYPE, airline_key, {"type": code, "automatic": True})
    return True


def type_slugs():
    """Every file-name suffix an airline's per-type picture can carry."""
    return tuple(illustrations.SHAPE_SLUGS) + tuple(illustrations._TYPE_VARIANT_SLUGS.values())


def illustration_filename_known(filename, state_dir=None):
    """Whether `filename` may hold artwork: a name in
    `_illustration_filenames()`, or `{airline}-{type slug}.png` for an
    airline whose own file name is in it (the exact-type tier of
    `illustrations.select_illustration()` looks for exactly that file)."""
    names = _illustration_filenames(state_dir)
    if filename in names:
        return True
    for slug in type_slugs():
        suffix = "-%s.png" % slug
        if filename.endswith(suffix) and filename[:-len(suffix)] + ".png" in names:
            return True
    return False


def _renamed_illustration_filenames(state_dir):
    """The artwork filenames of airlines the owner renamed: the new name's
    own key, plus one per aircraft-type variant the built-in airline has,
    so a renamed airline can be given artwork exactly as before."""
    filenames = set()
    for prefix, entry in name_overrides.load_name_overrides(state_dir).items():
        key = manual_resolutions.illustration_key_for_name(entry["airline_name"])
        if not key:
            continue
        filenames.add(key + ".png")
        built_in = enrich.static_airline_name_for_prefix(prefix)
        for shape in airline_sheet.artwork_shapes(built_in):
            filenames.add("%s-%s.png" % (key, shape))
    return filenames


def _carry_artwork_to_new_name(state_dir, from_name, to_name, shapes):
    """Carry a built-in airline's artwork to its new name through the one
    function both renames share."""
    airline_actions.carry_artwork_to_new_name(
        state_dir, from_name, to_name, [""] + ["-" + shape for shape in shapes])


_RENAME_FLASH_BY_RESULT = {
    manual_resolutions.ADD_REJECTED_NAME_TOO_LONG: FLASH_KEY_MANUAL_NAME_TOO_LONG,
    manual_resolutions.ADD_REJECTED_NAME_RESERVED: FLASH_KEY_MANUAL_NAME_RESERVED,
    manual_resolutions.ADD_REJECTED_PREFIX: FLASH_KEY_RENAME_STALE,
    manual_resolutions.ADD_REJECTED_FULL: FLASH_KEY_RENAME_FULL,
    name_overrides.SET_NAME_TAKEN: FLASH_KEY_RENAME_TAKEN,
}


parse_single_uploaded_file = upload_form.parse_single_uploaded_file


# The only fields the Quiet hours dialog posts; each echoed value is capped
# so a hostile body cannot inflate the re-rendered page.
_QUIET_WINDOW_FIELDS = ("quiet_hours_enabled", "quiet_hours_start", "quiet_hours_end")
_QUIET_WINDOW_ECHO_CAP = 16
_QUIET_TIME_FIELDS = ("quiet_hours_start", "quiet_hours_end")


def _quiet_window_from_form(form):
    """(errors, keywords): the field errors that refuse the posted quiet
    window, or the device-config keywords to write. With quiet hours on,
    both times are required (the shared resolvers treat an absent time as
    unchanged). With them off, an absent or empty time is not written, so
    the stored hours stay, while a posted time is still shape-checked and
    kept. An unchecked box posts nothing, which means off."""
    switched_on = form.get("quiet_hours_enabled") is not None
    if not switched_on:
        form = {
            name: value for name, value in form.items()
            if name not in _QUIET_TIME_FIELDS or value != ""}
    errors = {}
    times = form_post.resolve_quiet_hours_times(form, errors)
    enabled = form_post.resolve_quiet_hours_enabled(form, errors)
    if switched_on:
        for name in _QUIET_TIME_FIELDS:
            if form.get(name) is None:
                errors.setdefault(name, form_post.ERROR_QUIET_HOURS_TIME_SHAPE)
    if not errors and enabled["quiet_hours_enabled"] and (
            times["quiet_hours_start"] == times["quiet_hours_end"]):
        # A zero-length window rests the screen never; refusing it keeps the
        # row's "10:00 - 10:00" from reading as all day.
        errors["quiet_hours_end"] = form_post.ERROR_QUIET_HOURS_SAME_TIME
    if errors:
        return errors, None
    window = {"quiet_hours_enabled": enabled["quiet_hours_enabled"] is True}
    for name in _QUIET_TIME_FIELDS:
        if times[name] is not None:
            window[name] = times[name]
    return None, window


class SettingsActionsMixin:
    """The eight settings-action POST handlers. `Handler` inherits this
    ahead of `BaseHTTPRequestHandler` (`Handler(SettingsActionsMixin,
    BaseHTTPRequestHandler)`), so every method below runs with the full
    `self` a request handler provides (`self.args`, `self.read_form()`,
    `self._scoped_redirect()`, `self.send_html()`, `self.page_context()`,
    `self._page_shell_for()`, `self._not_found_page()`, `self._read_upload_body()`).
    """

    def _scoped_redirect(self, location):
        """303 to `location`, kept under the current device's URL prefix."""
        return self.redirect(device_scope.scoped(location))

    def _handle_illustration_replace(self, device, key):
        """POST /illustration/{key}.png — upload a replacement
        illustration, the first untrusted file upload this codebase
        handles. Membership-tests `key` before any path is built or
        body byte is read. Only the server's own Pillow re-encode is
        ever written to disk — the client's original bytes are never
        stored. The multipart body opens with the anti-forgery token part, which
        the dispatcher reads and checks (companion/upload_form.py) before this
        runs; the body it read is the one used here.
        """
        # Airlines unless the action URL names an allow-listed page that
        # opened the dialog (Health).
        query_values = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
        back = resolve_dialog.return_route(query_values.get(resolve_dialog.RETURN_FIELD, [None])[0])
        # Sent by the add-first-artwork dialog only: the aircraft type the
        # artwork is for. Validated before anything is stored.
        asked_type = query_values.get(DEFAULT_TYPE_QUERY_PARAM, [None])[0]
        filename = key + ".png"
        if not illustration_filename_known(filename, device.state_dir):
            return self.send_html(404, self._not_found_page())

        def refused(flash_key):
            # Names the artwork's airline (the key was checked above) and leads
            # to that airline's row of the editor.
            query = "flash=%s&%s=%s" % (quote(flash_key), ARTWORK_QUERY_PARAM, quote(key))
            return self._scoped_redirect("%s#airline-%s" % (
                resolve_dialog.with_query(back, query), artwork_airline.base_key(key)))

        raw = self._read_upload_body()
        if asked_type is None and raw is not None:
            # The script-free form sends the chosen type next to the file.
            asked_type = upload_form.parse_upload_type(self.headers.get("Content-Type"), raw)
        default_type = None if asked_type is None else airline_default_types.normalise_code(asked_type)
        if asked_type is not None and default_type is None:
            return refused(FLASH_KEY_ARTWORK_TYPE_INVALID)
        # A first picture of an airline always says which aircraft type it
        # shows: an airline has no picture of its own, only its types do.
        if default_type is None and artwork_airline.base_key(key) == key \
                and not illustrations.has_pictures(key, device.state_dir):
            return refused(FLASH_KEY_ARTWORK_TYPE_INVALID)

        if raw is None:
            # Over the size cap, or a body that could not be read at all.
            too_large = request_body.parse_content_length(self.headers) > MAX_ILLUSTRATION_UPLOAD_BYTES
            return refused(
                FLASH_KEY_ILLUSTRATION_TOO_LARGE if too_large else FLASH_KEY_ILLUSTRATION_REJECTED)

        payload = parse_single_uploaded_file(self.headers.get("Content-Type"), raw)
        if payload is None or len(payload) > MAX_ILLUSTRATION_UPLOAD_BYTES:
            return refused(FLASH_KEY_ILLUSTRATION_REJECTED)

        state_dir = device.state_dir
        override_dir = illustrations.override_dir_for_state_dir(state_dir)
        try:
            os.makedirs(override_dir, exist_ok=True)
        except OSError:
            return refused(FLASH_KEY_ILLUSTRATION_REPLACE_FAILED)

        # The raw upload's temp lives in override_dir (mkstemp: a unique
        # name, so two concurrent uploads of the same key can never
        # collide) so it never needs a cross-filesystem copy before
        # validate_illustration_file()/Image.open() read it back. The
        # encoded PNG is never staged as a file at all - it is built in
        # memory and published straight through atomic_io.atomic_write(),
        # which owns its own unique temp name and cleans it up on any
        # failure.
        raw_tmp_path = None

        def discard_raw_tmp():
            # Called before every answer is sent: the client must never see
            # the response while the raw upload still sits in the directory.
            if raw_tmp_path is not None:
                try:
                    os.unlink(raw_tmp_path)
                except OSError:
                    pass

        try:
            raw_tmp_fd, raw_tmp_path = tempfile.mkstemp(
                dir=override_dir, prefix="." + key + ".upload.", suffix=".tmp")
            with os.fdopen(raw_tmp_fd, "wb") as fh:
                fh.write(payload)

            # Reads format/dimensions from the header only, rejecting an
            # over-cap pixel count before any pixel data decodes — a
            # decompression-bomb upload is never expanded.
            problems = illustrations.validate_illustration_file(raw_tmp_path)
            if problems:
                for problem in problems:
                    print("illustration replace rejected for %r: %s" % (key, problem))
                discard_raw_tmp()
                return refused(_REFUSAL_FLASH.get(
                    illustrations.problem_category(problems), FLASH_KEY_ILLUSTRATION_REJECTED))

            with Image.open(raw_tmp_path) as img:
                rgba = img.convert("RGBA")
                buffer = io.BytesIO()
                rgba.save(buffer, format="PNG")
            discard_raw_tmp()

            override_path = illustrations.override_path_for_key(key, state_dir)
            atomic_io.atomic_write(override_path, buffer.getvalue())
            flash_key = FLASH_KEY_ILLUSTRATION_REPLACED
            if default_type and not _make_first_type_the_default(
                    self, state_dir, key, default_type):
                flash_key = FLASH_KEY_DEFAULT_TYPE_FAILED
            return self._scoped_redirect(
                resolve_dialog.with_query(back, "flash=%s" % quote(flash_key)))
        except Exception:
            discard_raw_tmp()
            return refused(FLASH_KEY_ILLUSTRATION_REPLACE_FAILED)
        finally:
            discard_raw_tmp()

    def _handle_manual_resolve_post(self, device):
        """POST /airlines/resolve — Step A of the two-step resolve flow.
        `prefix` is re-validated against the live unresolved-callsign
        registry, never trusted from the hidden form field; a stale
        prefix writes nothing. The illustration key on success is
        recomputed server-side from the just-persisted name, never from
        the form value. No CSRF token: relies on SameSite=Strict, like
        every other state-changing route.
        """
        form = self.read_form()
        state_dir = device.state_dir
        # Airlines unless the form names an allow-listed page that
        # started the flow (the dialog on Health).
        back = resolve_dialog.return_route(form.get(resolve_dialog.RETURN_FIELD))

        row = unresolved_row_for_prefix(state_dir, form.get("prefix"))
        # A prefix named on another frame since this row was drawn is stale
        # too: the registry is fleet-wide and must not be overwritten here.
        if row is None or row[0] in manual_resolutions.load_manual_resolutions(state_dir):
            return self._scoped_redirect(
                resolve_dialog.with_query(back, "flash=%s" % quote(FLASH_KEY_MANUAL_PREFIX_STALE)))
        prefix = row[0]

        result = manual_resolutions.add_entry(state_dir, prefix, form.get("airline_name"))

        if result == manual_resolutions.ADD_OK:
            registry = manual_resolutions.load_manual_resolutions(state_dir)
            entry = registry.get(prefix) or {}
            key = manual_resolutions.illustration_key_for_name(entry.get("airline_name"))
            outcome = airline_suggest.record_outcome(
                self.args.state_dir, prefix, entry.get("airline_name") or "")
            refused = _record_resolution(self, state_dir, key, form.get("default_type"), outcome)
            flash_key = FLASH_KEY_DEFAULT_TYPE_FAILED if refused else FLASH_KEY_MANUAL_RESOLVED
            # The editor's inline row stays on the table: artwork is added
            # from the row itself, not from a second step.
            if form.get("inline") or (
                    key and illustrations.resolved_illustration_path(key, state_dir) is not None):
                return self._scoped_redirect(
                    resolve_dialog.with_query(back, "flash=%s" % quote(flash_key)))
            return self._scoped_redirect(
                resolve_dialog.with_query(back, "resolve=%s&flash=%s" % (
                    quote(prefix, safe=""), quote(flash_key))))

        if result == manual_resolutions.ADD_REJECTED_PREFIX:
            flash_key = FLASH_KEY_MANUAL_NAME_EMPTY
        elif result == manual_resolutions.ADD_REJECTED_NAME_EMPTY:
            # add_entry() collapses "empty" and "supplied but unusable"
            # onto one result code; distinguish them here by re-reading
            # the same raw posted value, never re-deriving the regex.
            raw_name = form.get("airline_name")
            if isinstance(raw_name, str) and raw_name.strip():
                flash_key = FLASH_KEY_MANUAL_NAME_UNUSABLE
            else:
                flash_key = FLASH_KEY_MANUAL_NAME_EMPTY
        elif result == manual_resolutions.ADD_REJECTED_NAME_TOO_LONG:
            flash_key = FLASH_KEY_MANUAL_NAME_TOO_LONG
        elif result == manual_resolutions.ADD_REJECTED_NAME_RESERVED:
            flash_key = FLASH_KEY_MANUAL_NAME_RESERVED
        elif result == manual_resolutions.ADD_REJECTED_FULL:
            flash_key = FLASH_KEY_MANUAL_REGISTRY_FULL
        elif result == manual_resolutions.ADD_FAILED:
            flash_key = FLASH_KEY_MANUAL_SAVE_FAILED
        else:
            # An unrecognised result must still speak, never fall through
            # to no flash at all.
            flash_key = FLASH_KEY_MANUAL_SAVE_FAILED
        return self._scoped_redirect(
            resolve_dialog.with_query(back, "resolve=%s&flash=%s" % (
                quote(prefix, safe=""), quote(flash_key))))

    def _rename_redirect(self, flash_key, sheet_key=None):
        """Back to the Airline editor with `flash_key`; a refusal reopens the sheet."""
        query = "flash=%s" % quote(flash_key)
        if sheet_key:
            query = "%s=%s&%s" % (airline_sheet.SHEET_QUERY_PARAM, quote(sheet_key, safe=""), query)
        return self._scoped_redirect("%s?%s" % (airlines_page.MANAGE_ROUTE, query))

    def _handle_airline_rename_post(self, device):
        """POST /airlines/rename — set the owner's name for a built-in
        airline. `airline` is the built-in name and is re-validated against
        the built-in prefix table, never trusted: the prefixes the name
        applies to come from there. A name equal to the built-in one is a
        reset. The new name applies to flights stored from now on; history
        rows are untouched. No CSRF token: SameSite=Strict, like every
        other state-changing route.
        """
        form = self.read_form()
        state_dir = device.state_dir
        built_in = form.get("airline")
        prefixes = enrich.static_prefixes_for_name(built_in)
        if not prefixes:
            return self._rename_redirect(FLASH_KEY_RENAME_STALE)
        overrides = name_overrides.load_name_overrides(state_dir)
        sheet = airline_sheet.card_sheet(built_in, overrides)
        sheet_key = illustrations.normalise_airline_key(sheet["name"])
        raw_name = form.get("airline_name")
        name, rejection = manual_resolutions.check_name(raw_name)
        if rejection is None and airline_display.builtin_name(name) == built_in:
            return self._reset_airline_name(state_dir, prefixes, sheet_key)
        result = name_overrides.set_names(
            state_dir, prefixes, raw_name, own_builtin_name=built_in) if rejection is None else rejection
        if result == name_overrides.SET_OK:
            _carry_artwork_to_new_name(
                state_dir, sheet["name"], name, airline_sheet.artwork_shapes(built_in))
            return self._rename_redirect(FLASH_KEY_RENAMED)
        if result == manual_resolutions.ADD_REJECTED_NAME_EMPTY:
            flash_key = (
                FLASH_KEY_MANUAL_NAME_UNUSABLE if isinstance(raw_name, str) and raw_name.strip()
                else FLASH_KEY_MANUAL_NAME_EMPTY)
        else:
            flash_key = _RENAME_FLASH_BY_RESULT.get(result, FLASH_KEY_RENAME_SAVE_FAILED)
        return self._rename_redirect(flash_key, sheet_key)

    def _handle_airline_rename_reset_post(self, device):
        """POST /airlines/rename/reset — drop the owner's name for a
        built-in airline so new flights use SkyPane's name again."""
        form = self.read_form()
        prefixes = enrich.static_prefixes_for_name(form.get("airline"))
        if not prefixes:
            return self._rename_redirect(FLASH_KEY_RENAME_STALE)
        return self._reset_airline_name(device.state_dir, prefixes, None)

    def _reset_airline_name(self, state_dir, prefixes, sheet_key):
        if name_overrides.clear_names(state_dir, prefixes):
            return self._rename_redirect(FLASH_KEY_RENAME_RESET)
        return self._rename_redirect(FLASH_KEY_RENAME_SAVE_FAILED, sheet_key)

    def _handle_manual_resolution_delete(self, device, key):
        """POST /airlines/manual-resolutions/{prefix}/delete. `key` is
        normalised and used only as a dict key into
        `manual_resolutions.json`, never joined into a filesystem path.
        Deleting an already-absent prefix is success, not an error
        (idempotent double-submission tolerance); only a genuine write
        failure gets a failure flash.
        """
        prefix = manual_resolutions.normalise_prefix(key)
        if prefix is None:
            return self.send_html(404, self._not_found_page())

        state_dir = device.state_dir
        existed = prefix in manual_resolutions.load_manual_resolutions(state_dir)
        deleted = manual_resolutions.delete_entry(state_dir, prefix)
        if not deleted and existed:
            return self._scoped_redirect(
                "%s?flash=%s"
                % (airlines_page.MANAGE_ROUTE, quote(FLASH_KEY_MANUAL_DELETE_FAILED)))
        return self._scoped_redirect(airlines_page.MANAGE_ROUTE)

    def _handle_rule_add_post(self, device):
        """POST /settings/rules/add: the colour-rules editor's immediate
        add route, an action outside SETTINGS_ROUTE. `colour_rules.add_rule()`
        is the single validation authority; this handler validates
        nothing itself and maps every result to a flash key with an
        explicit branch, so an unrecognised result can never fall
        through silently. The form carries the per-session anti-forgery token.
        """
        form = self.read_form()
        state_dir = device.state_dir

        submitted_kind = form.get("rule_kind")
        submitted_key = form.get("rule_key")
        submitted_theme_id = form.get("rule_theme_id")

        result = colour_rules.add_rule(
            state_dir, submitted_kind, submitted_key, submitted_theme_id)

        if result == colour_rules.ADD_OK_NEW:
            return self._scoped_redirect(
                "%s?flash=%s" % (layout.DISPLAY_SPECIAL_LOOKS_ROUTE, quote(FLASH_KEY_RULE_ADDED)))
        if result == colour_rules.ADD_OK_REPLACED:
            # Both segments are already known-valid at this point (that is
            # exactly why add_rule() returned ADD_OK_REPLACED rather than
            # a rejection) — re-derived here, never trusted from the raw
            # form value (validate-then-echo).
            normalised_kind = colour_rules.normalise_rule_kind(submitted_kind)
            normalised_value = colour_rules.normalise_rule_value(
                normalised_kind, submitted_key)
            return self._scoped_redirect(
                "%s?flash=%s&rule=%s"
                % (layout.DISPLAY_SPECIAL_LOOKS_ROUTE, quote(FLASH_KEY_RULE_REPLACED),
                   quote(normalised_value, safe="")))
        if result == colour_rules.ADD_REJECTED_KEY:
            return self._rule_key_refused(device, form)
        if result == colour_rules.ADD_REJECTED_FULL:
            flash_key = FLASH_KEY_RULE_REGISTRY_FULL
        else:
            # ADD_REJECTED_KIND, ADD_REJECTED_THEME, ADD_FAILED, and any
            # unrecognised result all reuse the generic save-failed key —
            # a result must never fall through to no flash at all.
            flash_key = FLASH_KEY_RULE_SAVE_FAILED
        return self._scoped_redirect("%s?flash=%s" % (layout.DISPLAY_SPECIAL_LOOKS_ROUTE, quote(flash_key)))

    def _rule_key_refused(self, device, form):
        """A refused special-look key: a redirect to the New special look form,
        which shows the typed kind, key and look with the key's own error. The
        refusal is a page of its own, so a reload does not post the form again."""
        draft = {name: form.get(name, "") for name in page_context.RULE_DRAFT_FIELDS}
        draft[page_context.RULE_REFUSED_PARAM] = "1"
        return self._scoped_redirect(
            "%s?%s" % (layout.DISPLAY_SPECIAL_LOOK_NEW_ROUTE, urlencode(draft)))

    def _handle_rule_delete(self, device, kind, value):
        """POST /settings/rules/{kind}/{value}/delete. `kind` and
        `value` are re-normalised before any registry lookup — an
        unrecognised kind or malformed value 404s without touching the
        registry. Deleting an already-absent pair is success, not an
        error (idempotent double-submission tolerance).
        """
        normalised_kind = colour_rules.normalise_rule_kind(kind)
        if normalised_kind is None:
            return self.send_html(404, self._not_found_page())
        normalised_value = colour_rules.normalise_rule_value(normalised_kind, value)
        if normalised_value is None:
            return self.send_html(404, self._not_found_page())

        state_dir = device.state_dir
        registry = colour_rules.load_colour_rules(state_dir)
        existed = normalised_value in registry.get(normalised_kind, {})
        deleted = colour_rules.delete_rule(state_dir, normalised_kind, normalised_value)
        if deleted:
            return self._scoped_redirect(
                "%s?flash=%s" % (layout.DISPLAY_SPECIAL_LOOKS_ROUTE, quote(FLASH_KEY_RULE_DELETED)))
        if existed:
            return self._scoped_redirect(
                "%s?flash=%s" % (layout.DISPLAY_SPECIAL_LOOKS_ROUTE, quote(FLASH_KEY_RULE_DELETE_FAILED)))
        return self._scoped_redirect(layout.DISPLAY_SPECIAL_LOOKS_ROUTE)

    def _handle_calendar_disconnect_post(self, device):
        """POST /settings/calendar/disconnect. Two-step confirmation,
        server-side: a bare or non-matching confirm value renders the
        confirm page at 200 without touching anything — the client-side
        `confirm()` dialog is a misclick guard only, never the security
        control. Only an exact confirm match proceeds to clear the URL.
        """
        form = self.read_form()
        confirm = form.get(config_page.CALENDAR_DISCONNECT_CONFIRM_FIELD)
        if confirm != config_page.CALENDAR_DISCONNECT_CONFIRM_VALUE:
            ctx = self.page_context()
            body = config_page.calendar_disconnect_confirm_page(ctx)
            return self.send_html(200, self._page_shell_for(layout.DISPLAY_ROUTE, body, ctx))
        state_dir = device.state_dir
        if calendar_rules.save_calendar_url(
                state_dir, calendar_rules.CLEAR_CALENDAR_URL):
            return self._scoped_redirect(
                "%s?flash=%s" % (layout.DISPLAY_CALENDAR_ROUTE, quote(FLASH_KEY_CALENDAR_DISCONNECTED)))
        return self._scoped_redirect(
            "%s?flash=%s" % (layout.DISPLAY_CALENDAR_ROUTE, quote(FLASH_KEY_CALENDAR_SYNC_FAILED)))

    def _calendar_sheet_redirect(self, flash_key, error=None):
        """Back to the calendar connection page after a refusal, carrying
        the toast key and the page's own inline error code from a fixed
        vocabulary."""
        query = "flash=%s" % quote(flash_key)
        if error:
            query += "&%s=%s" % (config_page.CALENDAR_ERROR_PARAM, quote(error))
        return self._scoped_redirect("%s?%s" % (
            layout.DISPLAY_CALENDAR_CONNECT_ROUTE, query))

    def _handle_calendar_connect_post(self, device):
        """POST /settings/calendar/connect: the calendar sheet's own
        dedicated route — never the scoped settings handler, since a
        scoped POST carrying only `calendar_url` would read every
        absent checkbox on Display as an explicit OFF.

        Fetch first, save on success: the pasted link is read and parsed
        before anything is stored (`calendar_rules.connect_calendar_url`),
        so a refused or unreachable replacement leaves the working link
        and its flights exactly as they were and reopens the sheet with an
        explicit error. No caught error's text is ever read: it can
        contain the calendar URL.
        """
        form = self.read_form()
        signal = config_page.submitted_calendar_signal(form)
        if signal != config_page.CALENDAR_URL_SIGNAL_SET:
            return self._calendar_sheet_redirect(
                FLASH_KEY_CALENDAR_CONNECT_INVALID, config_page.CALENDAR_ERROR_INVALID)
        poll_lock = device_scope.poll_lock_for(device.state_dir)
        # Non-blocking: a poll cycle for this device in
        # flight means the link is not fetched now.
        if not poll_lock.acquire(blocking=False):
            return self._scoped_redirect(
                "%s?flash=%s" % (layout.DISPLAY_CALENDAR_ROUTE, quote(FLASH_KEY_CALENDAR_SYNC_DEFERRED)))
        try:
            result_code = calendar_rules.connect_calendar_url(
                device.state_dir, form.get("calendar_url") or "", poll_cycle.now_s())
        finally:
            poll_lock.release()
        if result_code == calendar_rules.FETCH_OK:
            return self._scoped_redirect(
                "%s?flash=%s" % (layout.DISPLAY_CALENDAR_ROUTE, quote(FLASH_KEY_CALENDAR_CONNECT_OK)))
        if result_code == calendar_rules.FETCH_SAVED_UNREAD:
            return self._scoped_redirect(
                "%s?flash=%s" % (layout.DISPLAY_CALENDAR_ROUTE, quote(FLASH_KEY_CALENDAR_SYNC_DEFERRED)))
        if result_code == calendar_rules.FETCH_REJECTED_URL:
            return self._calendar_sheet_redirect(
                FLASH_KEY_CALENDAR_CONNECT_INVALID, config_page.CALENDAR_ERROR_INVALID)
        return self._calendar_sheet_redirect(
            FLASH_KEY_CALENDAR_CONNECT_FAILED, config_page.CALENDAR_ERROR_UNREACHABLE)

    def _handle_quiet_hours_window_post(self, device):
        """POST /quick/quiet-hours/window: the Home dialog's save. Only the
        three quiet-hours keys are passed to `save_device_config`, so every
        other setting stays as stored. A refused value re-renders Home with
        the dialog open and writes nothing."""
        form = self.read_form()
        errors, window = _quiet_window_from_form(form)
        home = device_scope.scoped(layout.HOME_ROUTE)
        if errors:
            ctx = self.page_context(device)
            echoed = {
                name: (form.get(name) or "")[:_QUIET_WINDOW_ECHO_CAP]
                for name in _QUIET_WINDOW_FIELDS if name in form}
            body = home_page.render(
                ctx, quiet_errors=errors, quiet_submitted=echoed,
                place=self._detection_place(device))
            return self.send_html(400, self._page_shell_for(layout.HOME_ROUTE, body, ctx))
        try:
            device_config.save_device_config(device.state_dir, **window)
        except (ValueError, OSError):
            return self.redirect("%s?flash=%s" % (home, quote(FLASH_KEY_QUICK_FAILED)))
        saved = FLASH_KEY_QUIET_WINDOW_SAVED if window["quiet_hours_enabled"] else FLASH_KEY_QUIET_OFF
        return self.redirect("%s?flash=%s" % (home, quote(saved)))
