#!/usr/bin/env bash
# SkyPane -- VPS-side atomic, verified deploy.
#
# Runs ON THE VPS AS ROOT, invoked over ssh by deploy/deploy.sh, once
# deploy.sh has streamed one git SHA's committed tree into
# releases/.incoming-<sha>/. Re-running with the same sha while `current`
# already points at it never re-extracts the release, but it is not just a
# restart: every step runs again (requirements check, byte-compile, smoke
# test, firmware import, Caddy render and validation, state backup, migration
# dry run and the idempotent migration) except the staging and install of
# the units and the swap of `current`; the services are then restarted and
# probed.
#
# Flow: stage the release -> install/reinstall dependencies if their hash
# changed -> byte-compile -> smoke-test the release's own scripts ->
# import firmware -> render SkyPane's own Caddy site file and validate the
# whole host config with it in place -> stage the units and the backup gate
# beside their destinations -> back up state, dry-run then apply the fleet
# database migration -> move the live frame's state into its own directory
# when that has not happened yet (services stopped for the move) -> move the
# staged files into place, daemon-reload,
# enable, swap `current` atomically (ln -sfn + mv -T) -> restart services and
# reload Caddy only if the site file actually changed -> probe
# skypane-byos.service, skypane-companion.service, skypane-poll.timer and
# caddy.service (not the backup timer, and not the result of the last poll
# run), both HTTP(S) surfaces and the device server's own view of fleet.db.
#
# The migration is the one step that cannot be undone by putting the previous
# release back (that release refuses a migrated fleet.db), so it runs only
# after every step that can still abort without touching fleet.db. A failure
# before it leaves fleet.db, the units and `current` as they were; after it
# only the move of the staged files, daemon-reload, enable, the swap and the
# restarts remain. A failed probe rolls the swap back to the previous release
# (if one exists) and always exits non-zero, so a bad deploy leaves a red CI
# job and the previously-working code serving traffic; the rollback restores
# code, not data.
#
# The host's /etc/caddy/Caddyfile is shared with other projects on the
# same VPS, so this script only ever reads and validates it — it never
# writes it. SkyPane owns exactly one file, ${CADDY_SITE_FILE}
# (/etc/caddy/sites/skypane.caddy), which the host Caddyfile pulls in via
# a one-time `import sites/*.caddy` line (deploy/README.md). Backup and
# staging copies live in the same directory under leading-dot names that
# do not end in `.caddy`, so the import glob never loads them.
#
# Every system path below is an overridable variable, not hard-coded, so
# this whole flow can be exercised against a fake root in CI
# (deploy/tests/conftest.py) with no VPS and no real root.
# SKYPANE_ACTIVATE_ALLOW_NONROOT is for that use only — production always
# runs this script as root.
#
# skypane.env is parsed with a strict, anchored `sed` line regex below —
# never `source`d or `.`d. systemd's own EnvironmentFile= syntax is not
# shell syntax, and sourcing the operator's file here would execute it as
# root; a poison line in deploy/tests/conftest.py's fake env
# file proves this script never does that.
#
# Usage: activate.sh <sha> [<incoming-dir>]
set -euo pipefail

SHA="${1:?usage: activate.sh <sha> [<incoming-dir>]}"

SKYPANE_ROOT="${SKYPANE_ROOT:-/opt/skypane}"
INCOMING="${2:-${SKYPANE_ROOT}/releases/.incoming-${SHA}}"
VENV="${VENV:-${SKYPANE_ROOT}/venv}"
ENV_FILE="${ENV_FILE:-${SKYPANE_ROOT}/skypane.env}"
SYSTEMD_UNIT_DIR="${SYSTEMD_UNIT_DIR:-/etc/systemd/system}"
CADDYFILE="${CADDYFILE:-/etc/caddy/Caddyfile}"
CADDY_SITES_DIR="${CADDY_SITES_DIR:-/etc/caddy/sites}"
CADDY_SITE_FILE="${CADDY_SITE_FILE:-${CADDY_SITES_DIR}/skypane.caddy}"
BACKUP_GATE_DIR="${BACKUP_GATE_DIR:-/usr/local/lib/skypane}"
BACKUP_ROOT="${BACKUP_ROOT:-/var/lib/skypane-backup}"
STATE_DIR="${STATE_DIR:-${SKYPANE_ROOT}/state}"
KEEP_RELEASES="${KEEP_RELEASES:-5}"
PROBE_TIMEOUT_S="${PROBE_TIMEOUT_S:-30}"
SKYPANE_ACTIVATE_ALLOW_NONROOT="${SKYPANE_ACTIVATE_ALLOW_NONROOT:-0}"

RELEASE_DIR="${SKYPANE_ROOT}/releases/${SHA}"
CURRENT_LINK="${SKYPANE_ROOT}/current"
SITE_FILE_NAME="$(basename "${CADDY_SITE_FILE}")"
SITE_FILE_NEW="${CADDY_SITES_DIR}/.${SITE_FILE_NAME}.new"
SITE_FILE_PREV="${CADDY_SITES_DIR}/.${SITE_FILE_NAME}.prev"
# CADDY_REPLACED: the site file on disk was changed by this run.
# SITE_HAD_PREV: a site file existed before this run (SITE_FILE_PREV
# holds it). CADDY_RELOADED: Caddy has been told about the change — before
# that point a failure must put the old file back so the next unrelated
# reload does not pick up an unvalidated or unreleased config.
CADDY_REPLACED=0
SITE_HAD_PREV=0
CADDY_RELOADED=0
# Staging directories for the units and the backup gate (see "Staging the
# units"): empty until created, removed by the EXIT trap while set.
UNIT_STAGE_DIR=""
GATE_STAGE_DIR=""
# 1 while the live frame move has the services stopped: the EXIT trap starts
# them again on any failure, whatever state the move reached (every state of
# the move is served by the release that was running before).
SERVICES_STOPPED=0

echo "==> Root guard"
if [ "${SKYPANE_ACTIVATE_ALLOW_NONROOT}" != "1" ] && [ "$(id -u)" -ne 0 ]; then
    echo "activate.sh must run as root (invoked by deploy.sh over ssh with sudo)" >&2
    exit 1
fi

if ! [[ "${SHA}" =~ ^[0-9a-f]{7,40}$ ]]; then
    echo "activate.sh: invalid sha '${SHA}' (expected 7-40 lowercase hex characters)" >&2
    exit 1
fi

echo "==> Checking prerequisites (deploy/provision.sh must have run first)"
if [ ! -f "${ENV_FILE}" ]; then
    echo "activate.sh: ${ENV_FILE} not found — run deploy/provision.sh first" >&2
    exit 1
fi
if [ ! -x "${VENV}/bin/python3" ]; then
    echo "activate.sh: ${VENV}/bin/python3 not found — run deploy/provision.sh first" >&2
    exit 1
fi
if [ ! -d "${BACKUP_ROOT}/archives" ] || [ ! -d "${BACKUP_ROOT}/pulled" ]; then
    echo "activate.sh: ${BACKUP_ROOT}/{archives,pulled} not found — run deploy/provision.sh first" >&2
    exit 1
fi
if [ ! -d "${CADDY_SITES_DIR}" ]; then
    echo "activate.sh: ${CADDY_SITES_DIR} not found — run deploy/provision.sh first" >&2
    exit 1
fi
if [ ! -f "${CADDYFILE}" ] \
    || ! grep -Eq '^[[:space:]]*import[[:space:]]+(sites|/etc/caddy/sites)/\*\.caddy[[:space:]]*(#.*)?$' "${CADDYFILE}"; then
    echo "activate.sh: ${CADDYFILE} does not import SkyPane's site file —" \
        "add 'import sites/*.caddy' to /etc/caddy/Caddyfile (see deploy/README.md)" >&2
    exit 1
fi

echo "==> Parsing ${ENV_FILE} (strict anchored regex, never sourced)"
_extract_env() {
    # $1 = key. Anchored to column 0 with a fixed key name (no metachars
    # from the key ever reach sed as part of the pattern), one value per
    # match, last match wins — this only ever *reads* the file.
    sed -n "s/^${1}=\\(.*\\)\$/\\1/p" "${ENV_FILE}" | tail -n1
}
SKYPANE_PUBLIC_HOST="$(_extract_env SKYPANE_PUBLIC_HOST)"
SKYPANE_COMPANION_HOST="$(_extract_env SKYPANE_COMPANION_HOST)"
SKYPANE_BYOS_PORT="$(_extract_env SKYPANE_BYOS_PORT)"
SKYPANE_COMPANION_PORT="$(_extract_env SKYPANE_COMPANION_PORT)"
# Optional: only the first fleet migration needs it.
SKYPANE_BOOTSTRAP_ADMIN_EMAIL="$(_extract_env SKYPANE_BOOTSTRAP_ADMIN_EMAIL)"
# Optional second-hardware switch: only the exact value 1 counts, anything
# else (empty, 0, true, quoted text) is treated as unset. It is forwarded
# to the import step below because runuser runs it without this file.
SKYPANE_ENABLE_SECOND_HARDWARE="$(_extract_env SKYPANE_ENABLE_SECOND_HARDWARE)"
if [ "${SKYPANE_ENABLE_SECOND_HARDWARE}" != "1" ]; then
    SKYPANE_ENABLE_SECOND_HARDWARE=""
fi

for _host in "${SKYPANE_PUBLIC_HOST}" "${SKYPANE_COMPANION_HOST}"; do
    if [ -z "${_host}" ] || ! [[ "${_host}" =~ ^[A-Za-z0-9.-]+$ ]]; then
        echo "activate.sh: invalid or missing hostname in ${ENV_FILE} ('${_host}')" >&2
        exit 1
    fi
done
for _port in "${SKYPANE_BYOS_PORT}" "${SKYPANE_COMPANION_PORT}"; do
    if [ -z "${_port}" ] || ! [[ "${_port}" =~ ^[0-9]+$ ]]; then
        echo "activate.sh: invalid or missing port in ${ENV_FILE} ('${_port}')" >&2
        exit 1
    fi
done

# The value reaches a child command line as one quoted argument; the
# allow-list keeps anything else out before any change is made.
if [ -n "${SKYPANE_BOOTSTRAP_ADMIN_EMAIL}" ] \
    && ! [[ "${SKYPANE_BOOTSTRAP_ADMIN_EMAIL}" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$ ]]; then
    echo "activate.sh: invalid SKYPANE_BOOTSTRAP_ADMIN_EMAIL in ${ENV_FILE}" >&2
    exit 1
fi

echo "==> Staging release ${SHA}"
# Firmware is per-deploy input, not part of the immutable release tree:
# deploy.sh streams every published fw-v* release into
# ${INCOMING}/firmware-releases/ on *every* deploy, even a re-run of a
# sha that is already staged. Pull it out into its own directory before
# the release tree is either moved into place or discarded below, so a
# same-sha redeploy (the tag-push -> ci.yml dispatch flow always is one)
# still imports the firmware it just streamed instead of losing it.
FIRMWARE_RELEASES_DIR="${SKYPANE_ROOT}/releases/.firmware-${SHA}-$$"
rm -rf "${FIRMWARE_RELEASES_DIR}"
if [ -d "${INCOMING}/firmware-releases" ]; then
    mv -T "${INCOMING}/firmware-releases" "${FIRMWARE_RELEASES_DIR}"
fi
if [ ! -d "${RELEASE_DIR}" ]; then
    if [ ! -d "${INCOMING}" ]; then
        echo "activate.sh: incoming release not found: ${INCOMING}" >&2
        exit 1
    fi
    mv -T "${INCOMING}" "${RELEASE_DIR}"
else
    # Redeploying a sha already staged (a re-run job) - the freshly
    # streamed duplicate release tree is discarded (it is identical, by
    # definition of "same sha"), never re-extracted. Its firmware-releases/
    # was already pulled out above and is imported below regardless.
    rm -rf "${INCOMING}"
fi
chown -R root:root "${RELEASE_DIR}"
chmod -R go-w "${RELEASE_DIR}"
if [ -d "${FIRMWARE_RELEASES_DIR}" ]; then
    chown -R root:root "${FIRMWARE_RELEASES_DIR}"
    chmod -R go-w "${FIRMWARE_RELEASES_DIR}"
fi

echo "==> Checking requirements hash"
REQ_FILE="${RELEASE_DIR}/server/requirements.txt"
HASH_FILE="${VENV}/.requirements.sha256"
NEW_HASH="$(sha256sum "${REQ_FILE}" | awk '{print $1}')"
OLD_HASH="$(cat "${HASH_FILE}" 2>/dev/null || :)"
if [ "${NEW_HASH}" != "${OLD_HASH}" ]; then
    echo "    requirements changed - installing"
    "${VENV}/bin/pip" install --require-hashes --quiet -r "${REQ_FILE}"
    echo "${NEW_HASH}" > "${HASH_FILE}"
else
    echo "    requirements unchanged - skipping pip install"
fi

echo "==> Byte-compiling release (services cannot write __pycache__ under ProtectSystem=strict)"
"${VENV}/bin/python3" -m compileall -q "${RELEASE_DIR}"

echo "==> Smoke-testing release scripts"
if ! "${VENV}/bin/python3" "${RELEASE_DIR}/companion/app.py" --help >/dev/null 2>&1 \
    || ! "${VENV}/bin/python3" "${RELEASE_DIR}/server/poll_loop.py" --help >/dev/null 2>&1 \
    || ! "${VENV}/bin/python3" "${RELEASE_DIR}/stub-server/byos_server.py" --help >/dev/null 2>&1 \
    || ! "${VENV}/bin/python3" "${RELEASE_DIR}/deploy/backup/skypane_backup.py" --help >/dev/null 2>&1 \
    || ! "${VENV}/bin/python3" "${RELEASE_DIR}/server/history_maintenance.py" --help >/dev/null 2>&1 \
    || ! ( cd "${RELEASE_DIR}" && "${VENV}/bin/python3" -m server.fleet_migrate --help >/dev/null 2>&1 ) \
    || ! ( cd "${RELEASE_DIR}" && "${VENV}/bin/python3" -m server.live_frame_migrate --help >/dev/null 2>&1 ); then
    echo "activate.sh: smoke check failed for release ${SHA} - not swapping" >&2
    exit 1
fi

echo "==> Ensuring the firmware state directory"
FIRMWARE_STATE_DIR="${STATE_DIR}/firmware"
if [ ! -d "${FIRMWARE_STATE_DIR}" ]; then
    install -d -m 0750 "${FIRMWARE_STATE_DIR}"
fi
chown skypane:skypane "${FIRMWARE_STATE_DIR}"

echo "==> Firmware import"
# deploy.sh streams every published fw-v* release into
# releases/.incoming-<sha>/firmware-releases/ on every deploy of this sha,
# which the staging step above pulled out to ${FIRMWARE_RELEASES_DIR}
# (a directory of its own, not part of ${RELEASE_DIR}) before either
# moving or discarding the rest of the incoming tree. Importing here,
# before the swap, means a bad release (a hash/size mismatch) fails
# activation with the previous code still serving -- never half-imported
# firmware behind newly swapped code. ${FIRMWARE_RELEASES_DIR} is removed
# right after: publish_release() has already read and copied every image
# it accepted, so nothing is lost by discarding the source directory.
if [ -d "${FIRMWARE_RELEASES_DIR}" ]; then
    IMPORT_RC=0
    IMPORT_ENV=()
    if [ "${SKYPANE_ENABLE_SECOND_HARDWARE}" = "1" ]; then
        IMPORT_ENV=(env SKYPANE_ENABLE_SECOND_HARDWARE=1)
    fi
    ( cd "${RELEASE_DIR}" \
        && runuser -u skypane -- "${IMPORT_ENV[@]}" "${VENV}/bin/python3" -m server.firmware.cli \
            --state-dir "${STATE_DIR}" import-dir "${FIRMWARE_RELEASES_DIR}" ) || IMPORT_RC=$?
    rm -rf "${FIRMWARE_RELEASES_DIR}"
    if [ "${IMPORT_RC}" -ne 0 ]; then
        echo "activate.sh: firmware import failed for ${SHA} - not swapping" >&2
        exit 1
    fi
else
    echo "    no firmware-releases directory staged - skipping import"
fi

restore_site_file() {
    if [ "${SITE_HAD_PREV}" = "1" ]; then
        mv -f "${SITE_FILE_PREV}" "${CADDY_SITE_FILE}"
    else
        rm -f "${CADDY_SITE_FILE}"
    fi
    CADDY_REPLACED=0
}

# Invoked only through the EXIT trap below.
# shellcheck disable=SC2317,SC2329
on_exit() {
    local _rc=$?
    rm -f "${SITE_FILE_NEW}"
    if [ -n "${UNIT_STAGE_DIR}" ]; then
        rm -rf "${UNIT_STAGE_DIR}"
    fi
    if [ -n "${GATE_STAGE_DIR}" ]; then
        rm -rf "${GATE_STAGE_DIR}"
    fi
    if [ "${_rc}" -ne 0 ] && [ "${CADDY_REPLACED}" = "1" ] && [ "${CADDY_RELOADED}" != "1" ]; then
        restore_site_file || :
    fi
    if [ "${_rc}" -ne 0 ] && [ "${SERVICES_STOPPED}" = "1" ]; then
        echo "activate.sh: starting the services again after a failed deploy" >&2
        systemctl start skypane-byos.service skypane-companion.service skypane-poll.timer || :
    fi
}
trap on_exit EXIT

echo "==> Rendering SkyPane's Caddy site file and validating the host config"
"${RELEASE_DIR}/deploy/render_caddyfile.sh" "${RELEASE_DIR}/deploy/Caddyfile" \
    "${SKYPANE_PUBLIC_HOST}" "${SKYPANE_COMPANION_HOST}" > "${SITE_FILE_NEW}"
chmod 0644 "${SITE_FILE_NEW}"
if cmp -s "${SITE_FILE_NEW}" "${CADDY_SITE_FILE}" 2>/dev/null; then
    echo "    ${CADDY_SITE_FILE} unchanged - no Caddy reload needed"
    rm -f "${SITE_FILE_NEW}"
else
    if [ -f "${CADDY_SITE_FILE}" ]; then
        cp -p "${CADDY_SITE_FILE}" "${SITE_FILE_PREV}"
        SITE_HAD_PREV=1
    fi
    mv -f "${SITE_FILE_NEW}" "${CADDY_SITE_FILE}"
    CADDY_REPLACED=1
    # The site file is only meaningful inside the host config that imports
    # it (another project's blocks, global options), so the whole host
    # Caddyfile is what gets validated, not the snippet on its own.
    if ! runuser -u caddy -- caddy validate --config "${CADDYFILE}" --adapter caddyfile; then
        restore_site_file
        echo "activate.sh: Caddy config validation failed - site file restored, not swapping" >&2
        exit 1
    fi
fi

# prev is read *before* the swap below, so both the rollback path and the
# redeploy short-circuit can use it. A missing `current` (the very first
# deploy after cutover) makes readlink fail - the only spot in this
# script where a failure is deliberately swallowed instead of handled by
# an if/case, matching the plan's own reference implementation.
PREV_TARGET="$(readlink "${CURRENT_LINK}" || true)"
REDEPLOY=0
if [ -n "${PREV_TARGET}" ] && [ "${PREV_TARGET}" = "releases/${SHA}" ]; then
    REDEPLOY=1
fi

echo "==> Staging the units and the off-box backup gate"
# Copies into leading-dot directories beside their destinations (same
# filesystem, so the later move into place is a rename), under names that
# neither systemd nor the Caddy import glob loads. A failure here ends the
# deploy before fleet.db is touched; the EXIT trap removes the directories.
if [ "${REDEPLOY}" != "1" ]; then
    UNIT_STAGE_DIR="${SYSTEMD_UNIT_DIR}/.skypane-activate-${SHA}-$$"
    GATE_STAGE_DIR="${BACKUP_GATE_DIR}/.skypane-activate-${SHA}-$$"
    rm -rf "${UNIT_STAGE_DIR}" "${GATE_STAGE_DIR}"
    if ! install -d -m 0755 "${UNIT_STAGE_DIR}" "${GATE_STAGE_DIR}"; then
        echo "activate.sh: could not create the staging directories for ${SHA} - not swapping" >&2
        exit 1
    fi
    for _unit_file in "${RELEASE_DIR}"/deploy/skypane-*.service "${RELEASE_DIR}"/deploy/skypane-*.timer; do
        [ -e "${_unit_file}" ] || continue
        install -m 0644 "${_unit_file}" "${UNIT_STAGE_DIR}/$(basename "${_unit_file}")"
    done
    install -m 0755 "${RELEASE_DIR}/deploy/backup/backup_gate.py" "${GATE_STAGE_DIR}/backup_gate.py"
    chown root:root "${GATE_STAGE_DIR}/backup_gate.py"
else
    echo "    sha ${SHA} is already current - no units to stage"
fi

echo "==> Fleet database backup and migration"
# Runs before the swap and never at service start, and only after every step
# that can still abort without touching fleet.db: the previous release
# refuses a migrated fleet.db, so after this block only moving the staged
# files into place, daemon-reload, enable, the swap and the restarts remain.
# The backup comes first so a bad migration can always be undone from the
# archive; the dry-run proves the migration on a throwaway copy; both run as
# the service user so fleet.db is owned by it. Re-running with the same sha
# is harmless: the backup repeats and the migration is idempotent.
BACKUP_RC=0
runuser -u skypane -- "${VENV}/bin/python3" "${RELEASE_DIR}/deploy/backup/skypane_backup.py" \
    --state-dir "${STATE_DIR}" --archive-dir "${BACKUP_ROOT}/archives" --keep 14 || BACKUP_RC=$?
if [ "${BACKUP_RC}" -ne 0 ]; then
    echo "activate.sh: pre-migration backup failed for ${SHA} - not swapping" >&2
    exit 1
fi

OWNER_ARGS=()
if [ -n "${SKYPANE_BOOTSTRAP_ADMIN_EMAIL}" ]; then
    OWNER_ARGS=(--owner-email "${SKYPANE_BOOTSTRAP_ADMIN_EMAIL}")
fi

DRYRUN_RC=0
( cd "${RELEASE_DIR}" \
    && runuser -u skypane -- "${VENV}/bin/python3" -m server.fleet_migrate \
        --state-dir "${STATE_DIR}" ${OWNER_ARGS[@]+"${OWNER_ARGS[@]}"} --dry-run ) || DRYRUN_RC=$?
if [ "${DRYRUN_RC}" -ne 0 ]; then
    echo "activate.sh: fleet migration dry-run failed for ${SHA} - not swapping" >&2
    if [ "${DRYRUN_RC}" -eq 2 ] && [ -z "${SKYPANE_BOOTSTRAP_ADMIN_EMAIL}" ]; then
        echo "Action requise : ajoutez la ligne SKYPANE_BOOTSTRAP_ADMIN_EMAIL=votre-adresse@exemple.fr dans /opt/skypane/skypane.env, puis relancez le deploiement." >&2
    fi
    exit 1
fi

MIGRATE_RC=0
( cd "${RELEASE_DIR}" \
    && runuser -u skypane -- "${VENV}/bin/python3" -m server.fleet_migrate \
        --state-dir "${STATE_DIR}" ${OWNER_ARGS[@]+"${OWNER_ARGS[@]}"} ) || MIGRATE_RC=$?
if [ "${MIGRATE_RC}" -ne 0 ]; then
    echo "activate.sh: fleet migration failed for ${SHA} - not swapping" >&2
    exit 1
fi

echo "==> Live frame state move"
# The historical live frame kept its files in the state root; every frame has
# its own devices/<id>/ directory. The move runs once, only when the check
# reports work (exit 10), with the services that touch the frame's files
# stopped, and never deletes anything: the originals are kept in
# retired-legacy/. A failed move leaves the old layout or the new one, both of
# which the running release serves; the EXIT trap starts the services again.
LIVE_CHECK_RC=0
( cd "${RELEASE_DIR}" \
    && runuser -u skypane -- "${VENV}/bin/python3" -m server.live_frame_migrate \
        --state-dir "${STATE_DIR}" --check ) || LIVE_CHECK_RC=$?
if [ "${LIVE_CHECK_RC}" -eq 10 ]; then
    SERVICES_STOPPED=1
    systemctl stop skypane-poll.timer skypane-poll.service \
        skypane-history-maintenance.service skypane-byos.service skypane-companion.service
    LIVE_MOVE_RC=0
    ( cd "${RELEASE_DIR}" \
        && runuser -u skypane -- "${VENV}/bin/python3" -m server.live_frame_migrate \
            --state-dir "${STATE_DIR}" ) || LIVE_MOVE_RC=$?
    if [ "${LIVE_MOVE_RC}" -ne 0 ]; then
        echo "activate.sh: live frame state move failed for ${SHA} - not swapping" >&2
        exit 1
    fi
elif [ "${LIVE_CHECK_RC}" -ne 0 ]; then
    echo "activate.sh: live frame state check failed for ${SHA} - not swapping" >&2
    exit 1
else
    echo "    nothing to move"
fi

if [ "${REDEPLOY}" != "1" ]; then
    echo "==> Installing units and the off-box backup gate"
    for _staged in "${UNIT_STAGE_DIR}"/*; do
        [ -e "${_staged}" ] || continue
        mv -f "${_staged}" "${SYSTEMD_UNIT_DIR}/$(basename "${_staged}")"
    done
    mv -f "${GATE_STAGE_DIR}/backup_gate.py" "${BACKUP_GATE_DIR}/backup_gate.py"
    rm -rf "${UNIT_STAGE_DIR}" "${GATE_STAGE_DIR}"
    UNIT_STAGE_DIR=""
    GATE_STAGE_DIR=""
    systemctl daemon-reload
    # The history maintenance timer is enabled once by the owner after a dry
    # run (deploy/README.md "History maintenance"), so it is deliberately not
    # in the enable line below, the start lines or the probe: a deploy only
    # restarts it when it is already running, to pick up a changed unit.
    systemctl try-restart skypane-history-maintenance.timer || :
    # The owner command endpoint is enabled once by the owner after the
    # token exists (deploy/README.md "Owner command endpoint"), so, like
    # the timer above, a deploy only restarts it when it already runs.
    systemctl try-restart skypane-ops.service || :
    systemctl enable skypane-byos.service skypane-companion.service skypane-poll.timer skypane-backup.timer

    echo "==> Swapping current -> releases/${SHA}"
    ln -sfn "releases/${SHA}" "${SKYPANE_ROOT}/.current.tmp"
    mv -T "${SKYPANE_ROOT}/.current.tmp" "${CURRENT_LINK}"
else
    echo "==> Redeploying already-current sha ${SHA} - no unit install and no swap, restart and probe"
fi

echo "==> Restarting services"
systemctl restart skypane-byos.service
systemctl restart skypane-companion.service
systemctl restart skypane-poll.timer
systemctl start skypane-backup.timer
SERVICES_STOPPED=0

if [ "${CADDY_REPLACED}" = "1" ]; then
    CADDY_RELOADED=1
    systemctl reload caddy
fi

probe_once() {
    FAILED_PROBE=""
    for _unit in skypane-byos.service skypane-companion.service skypane-poll.timer caddy.service; do
        if ! systemctl is-active --quiet "${_unit}"; then
            FAILED_PROBE="unit:${_unit}"
            return 1
        fi
    done

    local _code
    _code="$(curl -sS -o /dev/null -w '%{http_code}' "http://127.0.0.1:${SKYPANE_BYOS_PORT}/device/v1/display" 2>/dev/null || echo 000)"
    if [ "${_code}" != "401" ]; then
        FAILED_PROBE="http:byos-loopback(${_code})"
        return 1
    fi

    _code="$(curl -sS -o /dev/null -w '%{http_code}' "http://127.0.0.1:${SKYPANE_COMPANION_PORT}/login" 2>/dev/null || echo 000)"
    if [ "${_code}" != "200" ]; then
        FAILED_PROBE="http:companion-loopback(${_code})"
        return 1
    fi

    local _out
    _out="$(curl -sS -o /dev/null -D - -w '%{http_code}' --resolve "${SKYPANE_PUBLIC_HOST}:443:127.0.0.1" "https://${SKYPANE_PUBLIC_HOST}/device/v1/display" 2>/dev/null || echo 000)"
    _code="$(printf '%s' "${_out}" | tail -n1)"
    if [ "${_code}" != "401" ] || ! printf '%s' "${_out}" | grep -qi '^Strict-Transport-Security:'; then
        FAILED_PROBE="https:byos(${_code})"
        return 1
    fi

    _out="$(curl -sS -o /dev/null -D - -w '%{http_code}' --resolve "${SKYPANE_COMPANION_HOST}:443:127.0.0.1" "https://${SKYPANE_COMPANION_HOST}/login" 2>/dev/null || echo 000)"
    _code="$(printf '%s' "${_out}" | tail -n1)"
    if [ "${_code}" != "200" ] || ! printf '%s' "${_out}" | grep -qi '^Strict-Transport-Security:'; then
        FAILED_PROBE="https:companion(${_code})"
        return 1
    fi

    return 0
}

# The unauthenticated display request is answered 401 before the device
# server looks at fleet.db, so the probe above cannot tell a healthy release
# from one that refuses every frame because fleet.db is newer than it,
# unreadable or not migrated. The release's own read-only check mode runs
# the device server's fleet.db view as the service user and prints one
# status line; a non-zero exit fails the probe.
probe_fleet() {
    local _out _rc=0
    _out="$(runuser -u skypane -- "${VENV}/bin/python3" "${CURRENT_LINK}/stub-server/byos_server.py" \
        --check-fleet --state-dir "${STATE_DIR}" 2>&1)" || _rc=$?
    if [ "${_rc}" -ne 0 ]; then
        _out="$(printf '%s' "${_out}" | tail -n1 | tr -cd '[:print:]')"
        FAILED_PROBE="fleet:${_out:-no output (exit ${_rc})}"
        return 1
    fi
    return 0
}

# After a rollback the previous release may be locked out of a fleet.db that
# the new release migrated. Its own read-only report says so; the exit code
# of the report is not read because pending steps of another database also
# make it non-zero.
warn_if_fleet_db_is_newer() {
    local _report _line
    _report="$( cd "${PREV_RELEASE_DIR}" \
        && runuser -u skypane -- "${VENV}/bin/python3" -m server.sqlite_migrations report \
            --state-dir "${STATE_DIR}" 2>/dev/null )" || :
    _line="$(printf '%s\n' "${_report}" | grep -m1 '^fleet\.db ' || :)"
    case "${_line}" in
        "fleet.db newer"*)
            echo "activate.sh: fleet.db is newer than ${PREV_TARGET}: the previous release now live refuses every frame until fleet.db is restored from the nightly backup (see deploy/README.md)" >&2
            ;;
        "")
            echo "activate.sh: could not check whether fleet.db is newer than ${PREV_TARGET} (its migration report did not run)" >&2
            ;;
        *) ;;
    esac
}

echo "==> Probing (timeout ${PROBE_TIMEOUT_S}s)"
PROBE_OK=0
_start_ts="$(date +%s)"
while :; do
    if probe_once && probe_fleet; then
        PROBE_OK=1
        break
    fi
    _now_ts="$(date +%s)"
    if [ $(( _now_ts - _start_ts )) -ge "${PROBE_TIMEOUT_S}" ]; then
        break
    fi
    sleep 1
done

if [ "${PROBE_OK}" != "1" ]; then
    echo "activate.sh: probe failed: ${FAILED_PROBE}" >&2
    for _unit in skypane-byos.service skypane-companion.service skypane-poll.timer skypane-backup.timer skypane-history-maintenance.service; do
        journalctl -u "${_unit}" -n 50 --no-pager || :
    done

    if [ -z "${PREV_TARGET}" ]; then
        echo "activate.sh: no previous release to roll back to" >&2
        exit 1
    fi

    echo "==> Rolling back to ${PREV_TARGET}"
    PREV_RELEASE_DIR="${SKYPANE_ROOT}/${PREV_TARGET}"

    ln -sfn "${PREV_TARGET}" "${SKYPANE_ROOT}/.current.tmp"
    mv -T "${SKYPANE_ROOT}/.current.tmp" "${CURRENT_LINK}"

    for _unit_file in "${PREV_RELEASE_DIR}"/deploy/skypane-*.service "${PREV_RELEASE_DIR}"/deploy/skypane-*.timer; do
        [ -e "${_unit_file}" ] || continue
        install -m 0644 "${_unit_file}" "${SYSTEMD_UNIT_DIR}/$(basename "${_unit_file}")"
    done
    systemctl daemon-reload

    # Only SkyPane's own site file is restored; the shared host Caddyfile
    # was never written. With no earlier site file (the first
    # release-layout deploy), the new one stays: the previous release has
    # no other way to be served over HTTPS.
    if [ "${CADDY_REPLACED}" = "1" ] && [ "${SITE_HAD_PREV}" = "1" ]; then
        restore_site_file
        systemctl reload caddy || :
    fi

    systemctl restart skypane-byos.service || :
    systemctl restart skypane-companion.service || :
    systemctl restart skypane-poll.timer || :
    systemctl try-restart skypane-ops.service || :

    probe_once || :
    warn_if_fleet_db_is_newer
    echo "activate.sh: rollback complete, last probe status: ${FAILED_PROBE:-ok}" >&2
    exit 1
fi

echo "==> Pruning old releases (keep ${KEEP_RELEASES})"
CURRENT_SHA="${SHA}"
PREV_SHA="${PREV_TARGET#releases/}"

declare -A _KEEP=()
_KEEP["${CURRENT_SHA}"]=1
if [ -n "${PREV_SHA}" ]; then
    _KEEP["${PREV_SHA}"]=1
fi

_RELEASE_LIST=()
while IFS= read -r _name; do
    _RELEASE_LIST+=("${_name}")
done < <(find "${SKYPANE_ROOT}/releases" -maxdepth 1 -mindepth 1 -type d -not -name '.incoming-*' -printf '%T@ %f\n' | sort -rn | awk '{print $2}')

for _name in "${_RELEASE_LIST[@]}"; do
    if [ "${#_KEEP[@]}" -ge "${KEEP_RELEASES}" ]; then
        break
    fi
    _KEEP["${_name}"]=1
done

for _name in "${_RELEASE_LIST[@]}"; do
    if [ -z "${_KEEP[${_name}]:-}" ]; then
        rm -rf "${SKYPANE_ROOT}/releases/${_name}"
    fi
done

find "${SKYPANE_ROOT}/releases" -maxdepth 1 -mindepth 1 -type d -name '.incoming-*' -exec rm -rf {} +

echo "==> Deploy of ${SHA} complete."
exit 0
