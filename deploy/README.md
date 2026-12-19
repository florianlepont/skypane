# deploy — SkyPane VPS deployment

Turns the render pipeline built earlier into an always-on,
internet-reachable server: an OVH VPS-1 running Ubuntu 26.04 LTS, Caddy
terminating TLS in front of `stub-server/byos_server.py`, and a systemd
timer driving `server/poll_loop.py` every 30 seconds. The device polls this real server over HTTPS
instead of a laptop-local stub. The operational side of
this same box is hardened: an atomic, self-verifying deploy (`activate.sh`), nightly
off-box backups, systemd sandboxing, and SSH hardening.

**Provider note:** the deployment target is OVH VPS-1 (2 vCPU / 4 GB RAM
/ 40 GB NVMe, Ubuntu 26.04, always-on). An earlier plan named Hetzner CX22;
that is history only. Every script and unit file below is
provider-agnostic (they target "a fresh Ubuntu box reachable over SSH"); only
this README's prose and the one-time human steps are provider-specific.

**SSH login note:** production logs in as the non-root `ubuntu` user with
passwordless sudo — current Ubuntu cloud images (including this VPS's
26.04 image) disable direct root SSH login by default, and this project's
own SSH hardening (`deploy/harden_sshd.sh`) sets
`PermitRootLogin no` explicitly on top of that once applied. Every example
below uses `ubuntu@<vps-ip>`; a direct root login will simply be refused
after the SSH hardening step has run.

## What each file does

| File | Purpose |
|------|---------|
| `skypane.env.example` | Template for the real, gitignored `skypane.env` — secrets and per-deployment config, read by systemd as root via `EnvironmentFile=` |
| `skypane-byos.service` | Runs `stub-server/byos_server.py` as the `skypane` user, bound to loopback, `--image-url-scheme https` |
| `skypane-poll.service` / `skypane-poll.timer` | A `Type=oneshot` unit invoking `server/poll_loop.py --once`, fired every 30s by the timer |
| `skypane-companion.service` | Runs `companion/app.py` as the `skypane` user, bound to loopback — the companion configuration web interface |
| `skypane-backup.service` / `.timer` | Nightly (03:15 UTC) oneshot snapshot of `/opt/skypane/state` into `/var/lib/skypane-backup/archives` — see "Backups" below |
| `skypane-history-maintenance.service` / `.timer` | Nightly (04:00 UTC) oneshot that rolls every frame's old battery readings up into hourly rows and prunes them, and clears diagnostic data older than 90 days; installed by every deploy, enabled once by the owner — see "History maintenance" below |
| `skypane-ops.service`, `ops/skypane_ops.py` | Owner command endpoint: runs one shell command per authenticated HTTPS request as `ubuntu`, for an operator who can only reach the VPS over HTTPS; installed by every deploy, inert until the owner creates its token and enables it — see "Owner command endpoint" below |
| `Caddyfile` | Template for SkyPane's own Caddy site file, `/etc/caddy/sites/skypane.caddy` (site blocks only, imported by the shared host Caddyfile — see "Caddy layout" below). Reverse-proxies the public hostname to `127.0.0.1:8642` (device protocol) and a second hostname to `127.0.0.1:8643` (companion interface; `config-<public-host>` by default, or its own domain), both with Caddy's automatic Let's Encrypt HTTPS and HSTS |
| `render_caddyfile.sh` | The one anchored, hostname-validated renderer `activate.sh` uses to turn `Caddyfile` into `/etc/caddy/sites/skypane.caddy` |
| `provision.sh` | Idempotent first-run setup on a fresh Ubuntu VPS: service user, packages, root-owned venv and `releases/`, `/etc/caddy/sites/`, the `skypane-backup` user/directories, ufw, SSH hardening |
| `harden_sshd.sh` | Writes and validates the `/etc/ssh/sshd_config.d/00-skypane.conf` drop-in; called by `provision.sh`, never with its failure swallowed |
| `deploy.sh` | Ships exactly one git SHA's committed tree (`git archive \| ssh`) to the VPS and runs that release's own `activate.sh` there |
| `activate.sh` | Runs on the VPS as root: stages the release, installs SkyPane's Caddy site file (never the shared host Caddyfile) and validates the host config, stages the units, backs up and migrates `fleet.db`, then installs the units, swaps `current` atomically, restarts services, probes `skypane-byos`, `skypane-companion`, `skypane-poll.timer` and `caddy` (not the backup timer), both HTTP(S) surfaces and the device server's own read of `fleet.db`, and rolls back automatically on a failed probe (saying so when `fleet.db` is then newer than the previous release) |
| `backup/skypane_backup.py` | The nightly snapshot job itself (runs as `skypane`, invoked by `skypane-backup.service`) |
| `backup/backup_gate.py` | The forced-command gate (`list` / `get NAME` / `ack NAME`) installed for the `skypane-backup` SSH key |
| `backup/install-backup-key.sh` | Installs the Mac's pull key into `skypane-backup`'s `authorized_keys` with the forced command |
| `backup/mac/skypane-backup-pull.sh` + `install-launchagent.sh` | The Mac-side pull client and its one-command launchd installer |

## One-time human steps (dashboard, no CLI equivalent exists)

These require the OVH Manager web console — a single one-off VPS doesn't
warrant OVH API automation, so this is a plain manual step rather than a
scripted one:

1. In the existing OVH Manager account, order/create a **VPS-1** instance
   (2 vCPU / 4 GB RAM / 40 GB NVMe) with an **Ubuntu** image, in the
   **Gravelines** or **Strasbourg** datacenter.
2. Attach the SSH public key (`~/.ssh/id_ed25519.pub`) at creation time, or
   add it to the instance's SSH keys immediately after if the console
   requires a separate step.
3. Note the server's public IPv4 address once provisioning finishes.
4. Determine the public hostname Caddy will request a certificate for.
   OVH VPS instances get a real, stable public DNS name at
   `vps-<id>.vps.ovh.net` (visible in the OVH Manager or via reverse DNS
   lookup on the IP) — prefer that over the nip.io fallback below, since
   it needs no per-deployment hostname substitution and is a real domain
   from day one. If no such name is available, fall back to the nip.io
   pattern: replace the IP's dots with dashes and append `.nip.io` —
   `203.0.113.10` becomes `203-0-113-10.nip.io` (see `Caddyfile`'s comment
   for how nip.io resolution works). Either way, Caddy just needs *a*
   hostname that already resolves to this VPS's IP for the Let's Encrypt
   HTTP-01 challenge to succeed.
5. Decide the companion interface's hostname. By default `provision.sh`
   uses `config-<public-host>`, which resolves by itself only for a nip.io
   host. With a real DNS name, either create a record for
   `config-<public-host>` or give the companion its own name: an A record
   pointing at the VPS's IPv4 (no AAAA unless it is the VPS's real IPv6,
   or the certificate challenge can fail). Production has used
   `skypane.algernon.is` for the companion since 2026-09-23.

No OVH API token or credential is needed anywhere in this flow — the VPS
is created by hand in the console, and everything after that point is
either a script Claude/you run once (`provision.sh`), a script run on
every code change (`deploy.sh`), or one manual file written directly on
the VPS (`skypane.env`, see below) — never a dashboard click.

## First-time provisioning

```bash
scp -r deploy ubuntu@<vps-ip>:/home/ubuntu/deploy
ssh ubuntu@<vps-ip> "sudo /home/ubuntu/deploy/provision.sh <public-host> [<companion-host>]"
```

`<public-host>` is the hostname from step 4 above — either the VPS's real
public DNS name (e.g. `<public-host>`) or a nip.io fallback
(e.g. `203-0-113-10.nip.io`). `<companion-host>` is the name from step 5;
leave it out to get `config-<public-host>`. Production:

```bash
sudo ./deploy/provision.sh <public-host> skypane.algernon.is
```

`provision.sh` prepares the machine only — the service user, a root-owned
`releases/` directory and Python venv, the `/etc/caddy/sites/` directory
(root:root 0755), the `skypane-backup` pull user and its directories, ufw,
and the SSH hardening drop-in below. It does **not** install the systemd
units or render SkyPane's Caddy site file: `deploy.sh`'s `activate.sh`
does that on every deploy, so the units and the site file always match whatever code is actually running (see "Ship the code"
below). It never edits the host `/etc/caddy/Caddyfile` either — that file
is shared with other sites (see "Caddy layout" below) — and prints a
reminder instead if the one-time `import sites/*.caddy` line is still
missing. It is idempotent — re-run it after editing `provision.sh` or
`harden_sshd.sh` themselves to apply the change.

## Caddy layout (host Caddyfile shared with other projects)

The VPS's Caddy also serves another project (`cortege.algernon.is`,
`cortege-files.algernon.is`), so `/etc/caddy/Caddyfile` is **not**
SkyPane's file and no SkyPane script ever writes it:

| Path | Owner | Written by |
|------|-------|-----------|
| `/etc/caddy/Caddyfile` | shared host config: global options, other projects' sites, one `import sites/*.caddy` line | hand-edited by the operator only |
| `/etc/caddy/sites/skypane.caddy` | SkyPane's two site blocks (device + companion) | `activate.sh`, on every deploy |
| `/etc/caddy/sites/.skypane.caddy.prev` | the previous site file, for restore/rollback | `activate.sh` (the leading dot and `.prev` suffix keep it out of the `*.caddy` import glob) |

The host Caddyfile needs exactly one line, added once by hand (a relative
`import` resolves against `/etc/caddy/`; `import /etc/caddy/sites/*.caddy`
works too):

```caddyfile
import sites/*.caddy
```

`activate.sh` refuses to deploy — before touching anything — if that line
or `/etc/caddy/sites/` is missing, with a message pointing here. On every
deploy it renders `sites/skypane.caddy`, and if the result differs from
the file already there it backs up the old one, moves the new one in,
and validates the **whole** host config
(`caddy validate --config /etc/caddy/Caddyfile`). A validation failure
restores the previous site file (or removes the new one if there was
none) and stops before the release swap; Caddy is only reloaded after the
swap, and an unchanged site file means no reload at all.

### One-time migration of an existing host

A host provisioned before this layout still carries SkyPane's two site
blocks inline in `/etc/caddy/Caddyfile`. Migrate it once, by hand, before
the first release-layout deploy:

```bash
ssh ubuntu@<vps-ip>
sudo cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.pre37    # backup first
sudo install -d -o root -g root -m 0755 /etc/caddy/sites   # provision.sh also does this
sudoedit /etc/caddy/Caddyfile
#   - delete SkyPane's two site blocks (the device host and the companion
#     host, e.g. skypane.algernon.is) - leave every other block alone
#   - add the line:  import sites/*.caddy
# Do NOT reload Caddy yet: until activate.sh writes sites/skypane.caddy,
# a reload would drop SkyPane's sites.
```

Then run the first deploy (`deploy/deploy.sh ubuntu@<vps-ip>` or the CI
workflow): `activate.sh` writes `/etc/caddy/sites/skypane.caddy`,
validates the whole host config and reloads Caddy. Afterwards check both
SkyPane and the other project still answer:

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://<public-host>/device/v1/display   # expect 401
curl -sI https://cortege.algernon.is | head -1   # expect its usual status line
```

To revert the migration, put the old host file back and reload:

```bash
ssh ubuntu@<vps-ip> "sudo cp /etc/caddy/Caddyfile.pre37 /etc/caddy/Caddyfile \
    && sudo rm -f /etc/caddy/sites/skypane.caddy \
    && sudo systemctl reload caddy"
```

The restored `.pre37` file carries SkyPane's blocks inline and no import
line; `skypane.caddy` is removed too so a later re-added import line can
never define the same site addresses twice (Caddy refuses to load that).

**SSH hardening runs as part of this step.** `provision.sh` calls
`harden_sshd.sh`, which writes `/etc/ssh/sshd_config.d/00-skypane.conf`
(`PermitRootLogin no`, password/keyboard-interactive/empty-password
authentication all disabled, `MaxAuthTries 3`), validates the *whole*
resulting configuration with `sshd -t` before reloading anything, and
restores the previous drop-in (or removes a newly-written one) if
validation fails — a bad drop-in is never allowed to reach a running
sshd. Even so, the standard discipline for any live SSH change applies:
**keep your current session open** while you run `provision.sh`, and only
close it after confirming a second session can still log in:

```bash
# Session 1 (keep open): run provision.sh as above.
# Session 2, from your laptop, once provision.sh has finished:
ssh -o PreferredAuthentications=publickey ubuntu@<vps-ip> true && echo LOGIN-OK
ssh -l root <vps-ip> true    # expect: Permission denied (PermitRootLogin no)
sudo sshd -T | grep -Ei '^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication|maxauthtries) '
```

To change the companion or device hostname later, edit
`SKYPANE_PUBLIC_HOST`/`SKYPANE_COMPANION_HOST` in `/opt/skypane/skypane.env`
on the VPS and run `deploy/deploy.sh ubuntu@<vps-ip>` again — `activate.sh`
re-renders `/etc/caddy/sites/skypane.caddy` from those values and
validates it on every deploy, so there is no SkyPane Caddy config to
hand-edit. Users log in again once,
since the session cookie belongs to the old hostname.

## Write the real env file (once, by hand, on the VPS)

`skypane.env` is never shipped by `deploy.sh`, never committed, and never
leaves the VPS. Create it directly there, root-owned and mode 600 —
systemd reads `EnvironmentFile=` as root, before dropping privileges to
each unit's own `User=`, and no service process reads this file directly
as the `skypane` user (confirmed by grepping every `os.environ` read in
this codebase):

```bash
ssh ubuntu@<vps-ip>
sudo install -m 600 -o root -g root deploy/skypane.env.example /opt/skypane/skypane.env
sudo nano /opt/skypane/skypane.env   # fill in the SKYPANE_AUTH0_* values, confirm
                                        # SKYPANE_PUBLIC_HOST and SKYPANE_COMPANION_HOST
                                        # match the public hosts above, and set
                                        # SKYPANE_OFFBOX_MARKER=/var/lib/skypane-backup/pulled/last-pull
```

**Companion sign-in:** Auth0 is the only sign-in and is required: the
companion refuses to start without all three `SKYPANE_AUTH0_*` variables
(see "Sign-in (Auth0)"). Secrets are written by hand on the VPS only, same
discipline as every other secret in this file.

**Upgrade note:** an existing `skypane.env` that still contains
`SKYPANE_COMPANION_PASSWORD` or `SKYPANE_LEGACY_PASSWORD_LOGIN` keeps
working. Both are ignored and can be deleted at leisure.

Device enrolment no longer has a secret to fill in here — see the next
section.

## Device enrolment (per-device secret)

Each frame carries its own enrolment secret in flash, never a value
shared across devices. This VPS stores only the SHA-256 hash of that
secret, in `fleet.db` (`devices` for a paired frame, `pending_devices` for
a frame waiting to be paired); the device server reads it from there on
every request and from nowhere else. `POST /device/v1/setup` issues a
fresh bearer token only when the MAC is registered and the presented
secret hashes to the value on file; a wrong secret (including a stale
shared one, or another device's) is refused and the device's existing token
keeps working. If `fleet.db` is absent, not migrated, unreadable or newer
than the release, every frame is refused (setup 403, display and log 401)
until it answers again: there is no fallback to another file.

1. **Provision a frame.** Connect it over USB and run
   `firmware/provision.sh <serial-port>` — it generates a random secret,
   writes it into the device's flash, and prints the frame's MAC and the
   secret's SHA-256 hash.

2. **Register it on the VPS**, using the MAC and hash `provision.sh`
   just printed (the frame then shows a pairing code, see "Pairing,
   retiring and re-activating a frame"):

   ```bash
   FLEET="sudo -u skypane /opt/skypane/venv/bin/python3 /opt/skypane/current/stub-server/fleet_cli.py --state-dir /opt/skypane/state"
   ssh <ssh-target> "$FLEET devices register-pending --mac <mac> --secret-sha256 <hash>"
   ```

   Takes effect immediately: `byos_server.py` reads `fleet.db` on every
   request, so no restart is needed.

3. **List or remove devices** the same way:

   ```bash
   ssh <ssh-target> "$FLEET devices list"
   ssh <ssh-target> "$FLEET devices pending-list"
   ssh <ssh-target> "$FLEET devices remove --mac <mac>"
   ```

4. **Re-provisioning** (running `provision.sh` again generates a new
   secret) needs the stored hash replaced. For a registered frame:

   ```bash
   ssh <ssh-target> "$FLEET devices replace-secret --mac <mac> --secret-sha256 <hash>"
   ```

   A frame still waiting to be paired is removed (`devices remove`) and
   registered again with `register-pending`.

5. **Force a re-enrolment** (e.g. a suspected leaked token) with
   `revoke-token`. No restart is needed:

   ```bash
   ssh <ssh-target> "$FLEET devices revoke-token --mac <mac>"
   ```

   The frame re-enrols with its own secret on its next wake, with no
   reflash and no other operator action.

`fleet_cli.py` is the only operator tool: the earlier registry-file tool
no longer exists.

## Fleet database

Users, locations and devices live in `fleet.db` (SQLite, WAL) in the state
directory, mode 0600, owned by `skypane`. It is created and filled by
`server/fleet_migrate.py`, which `deploy/activate.sh` runs on every deploy
after an automatic backup and a `--dry-run`, before the symlink swap. The
migration never runs at service start.

- **Bootstrap.** The first migration needs the administrator's email.
  Add `SKYPANE_BOOTSTRAP_ADMIN_EMAIL=<address>` to `/opt/skypane/skypane.env`
  once, before the first deploy that carries the fleet database. This is
  the only manual step; without it the dry-run exits 2 and the deploy stops
  with a message saying so. The value is validated before anything changes
  and is ignored once the database is migrated.
- **Idempotent.** `python3 -m server.fleet_migrate --state-dir
  /opt/skypane/state [--owner-email <address>] --dry-run` reports what
  would change and writes nothing; running the real migration twice leaves
  the database as it was.
- **Expand only, one-time import.** `fleet_migrate` can still import a
  legacy `devices.json` and `byos_state.json` into `fleet.db`, and never
  modifies or removes them. The device server no longer reads or writes
  those two files: they are retired, and the owner-run command in "Retiring
  the legacy files (owner runbook)" moves them aside. The same step brings
  `fleet.db` to the current schema, 8 (see "Schema v8 and rollback"), after
  which the previous release can no longer be put back on this state.
- **Two migration policies, one mechanism.** `server/sqlite_migrations.py`
  runs the schema steps of both databases. `fleet.db` uses `immediate`/
  `refuse`: each step runs in one `BEGIN IMMEDIATE` transaction with its
  version bump, and a file newer than the code is refused and never written.
  `history.db` uses `idempotent`/`keep`: its steps are all safe to run twice,
  run on every first open of a file in a process (the poll oneshot and the
  companion can open a fresh or older file at the same moment), and a newer
  file is kept, not refused. `python3 -m server.sqlite_migrations report
  --state-dir /opt/skypane/state` shows both read-only.
- **Pending frames are skipped.** A legacy MAC that is already a pending
  (or retired) frame in `fleet.db` is not imported as a device, since the
  pairing flow owns it; the migration prints `skip device <mac>: already a
  pending frame`. Once the frame is paired it is an ordinary device.
- **Operator tool.** `stub-server/fleet_cli.py` manages the database:

  ```bash
  FLEET="sudo -u skypane /opt/skypane/venv/bin/python3 /opt/skypane/current/stub-server/fleet_cli.py --state-dir /opt/skypane/state"
  ssh <ssh-target> "$FLEET users add --email someone@example.org --role user"
  ssh <ssh-target> "$FLEET users list"
  ssh <ssh-target> "$FLEET locations add --name 'Orly east' --latitude 48.72 --longitude 2.38 --timezone Europe/Paris"
  ssh <ssh-target> "$FLEET devices add --mac <mac> --secret-sha256 <hash> --owner-email someone@example.org --location-id <id>"
  ssh <ssh-target> "$FLEET devices list"
  ssh <ssh-target> "$FLEET hardware list"
  ```

  `devices assign`, `set-location`, `remove`, `revoke-token` and
  `users disable|enable`, `register-pending`, `pending-list`,
  `replace-secret` and `retire`/`reactivate` complete the set. It writes
  `fleet.db` only.
- **Backup and restore.** `fleet.db` is in every nightly archive as a
  consistent online copy (its `-wal`/`-shm` files are never archived). To
  restore it, stop `skypane-byos`, extract `fleet.db` from the tarball into
  `/opt/skypane/state` (`tar -xzf <archive> -C /opt/skypane/state fleet.db`),
  `chown skypane:skypane` it, `chmod 0600` it, and start `skypane-byos`.
- **Health signal.** byos writes `fleet_status.json` in the state directory
  (`ok`, `absent` or `fault`) for the companion's health signals (the
  navigation dot and the System view). It is derived, so it is not backed up.

## Retiring the legacy files (owner runbook)

The owner approved retiring the rollback-era data on 2026-11-28 (the
decisions are recorded in
`.planning/workstreams/v1-2/phases/67-project-and-code-optimisation/67-RETIREMENT-GATE.md`;
`wake_epochs` was decided KEEP and is untouched). What the release does and
does not change:

- The device server reads identity from `fleet.db` only. `devices.json` and
  `byos_state.json` are neither read nor written; the earlier registry tool is gone.
- The merge of per-frame airline registries and artwork into the fleet root
  is gone, and the backup no longer lists the per-frame copies.
- `fleet.db` goes to the current schema (8) during the deploy; its step 5
  removes the `legacy-admin` session value from `sessions`. **The previous
  release cannot open the migrated file** (it stops with "newer than
  supported"), so after the schema step the previous release can no longer
  be put back on this state. The way back is the nightly backup (see the
  "Schema vN and rollback" sections and "Restore"). The deploy itself stays
  manual and is run by the owner; nothing below deploys anything.
- The legacy files are not deleted by the release. A separate owner-run
  command, `server.retire_legacy_state`, moves them aside. Nothing is ever
  deleted by it.

Run the steps in order, on the VPS, as the service user. Commands that start
with `python3 -m server.` must run from the release directory, as in the
examples. The expected outputs below are those of a state still at schema 4;
on a state already past schema 5, only the quarantine of step 4 applies, and
the report there reads `current=8 target=8`.

1. **Before the deploy, read only.** From the current (old) release:

   ```bash
   sudo -u skypane /bin/sh -c 'cd /opt/skypane/current && exec /opt/skypane/venv/bin/python3 -m server.fleet_migrate --state-dir /opt/skypane/state --dry-run'
   sudo -u skypane /bin/sh -c 'cd /opt/skypane/current && exec /opt/skypane/venv/bin/python3 -m server.sqlite_migrations report --state-dir /opt/skypane/state'
   ```

   Good: the dry run prints `nothing to do` (it writes nothing). The report
   prints one line per database. If the report answers `No module named
   server.sqlite_migrations`, the running release predates the command: skip
   it, the same report is run after the deploy (step 4). Its exit status is
   0 when nothing is pending (a missing database and a database newer than
   the release also exit 0), 3 when a step is pending (on `fleet.db` at
   schema 4 from the new release, step 5 is listed with the number of
   `legacy-admin` session rows it would delete), and 2 when a file cannot be
   read. Stop on 2, or on a `newer` line you did not expect.
2. **Confirm the backup.** The deploy takes its own backup right before the
   migration, but check that the nightly one exists and verifies:

   ```bash
   sudo sh -c 'cd /var/lib/skypane-backup/archives && ls -1t skypane-state-*.tar.gz | head -2'
   sudo sh -c 'cd /var/lib/skypane-backup/archives && sha256sum -c "$(ls -1t skypane-state-*.tar.gz | head -1).sha256"'
   ```

   Good: a recent archive and `OK` from the checksum. Keep that archive
   name: it is the schema 4 recovery point.
3. **Deploy** with the usual manual process ("Production deploy (started by
   hand)"). `activate.sh` backs up, runs `fleet_migrate --dry-run` (which
   prints `upgrade fleet.db schema 4 -> 5`) and then the migration, after
   the Caddy validation and the staging of the units and before the swap;
   a failure up to the migration leaves `fleet.db` untouched and the old
   release serving.
4. **After the services restart, check and quarantine.** First the report
   again, from the new release:

   ```bash
   sudo -u skypane /bin/sh -c 'cd /opt/skypane/current && exec /opt/skypane/venv/bin/python3 -m server.sqlite_migrations report --state-dir /opt/skypane/state'
   ```

   Good: `fleet.db ok current=5 target=5 pending=0`, exit status 0. A
   per-frame `devices/<id>/history.db` can stay `pending` (exit status 3) for
   a frame the poll never opens (a directory not listed in `fleet.db`, or a
   frame whose hardware the poll cannot render). A `history.db` takes its
   stamp when the current release first opens it, nothing is refused, so
   this is expected and harmless; the line turns `ok` once the poll opens it.
   Then the quarantine, dry run first. It lists the legacy files and per-frame copies
   it finds, with counts and sizes only, and changes nothing:

   ```bash
   sudo -u skypane /bin/sh -c 'cd /opt/skypane/current && exec /opt/skypane/venv/bin/python3 -m server.retire_legacy_state --state-dir /opt/skypane/state'
   ```

   If the output is what you expect, run it again with `--apply`:

   ```bash
   sudo -u skypane /bin/sh -c 'cd /opt/skypane/current && exec /opt/skypane/venv/bin/python3 -m server.retire_legacy_state --state-dir /opt/skypane/state --apply'
   ```

   It renames the files into `/opt/skypane/state/retired-legacy/<UTC date>/`
   (per-frame copies under `devices/<id>/` inside it), keeps their mode,
   deletes nothing and overwrites nothing. A second run prints `nothing to
   do`. It refuses with exit status 2, moving nothing, if `fleet.db` is not
   migrated or readable, if a legacy device is missing from `fleet.db`, or
   if a per-frame copy exists without its older marker file. A secret or
   token that differs from `fleet.db` is only reported: since this release
   `fleet.db` is the only writer, so it holds the newer value.
5. **Verify.** The Fleet page lists every frame; a frame wakes and receives
   its image; `systemctl status skypane-byos skypane-companion` is active;
   the next nightly backup run prints no `not in include list` line for the
   moved files (they are archived under `retired-legacy/`).
6. **Restore, if needed.** To undo only the quarantine, stop `skypane-byos`
   and move the files back with `mv` as the `skypane` user, for example
   `mv retired-legacy/<UTC date>/devices.json .`; they are then ignored by
   the release, so this is only for inspection. To go back to the previous
   release, restore the archive from step 2 together with that release: stop
   the services, follow "Restore" below with that archive (it brings back a
   schema 4 `fleet.db`), point `current` at the previous release, start the
   services. Whatever was written to `fleet.db` after the backup is lost.

Two policies explain the exit codes and refusals above: `fleet.db` migrates
immediately and refuses a newer file, `history.db` migrates idempotently and
keeps a newer file (see "Fleet database"). The previous release, started on
a `fleet.db` newer than it supports, shows a fleet fault in Health and cannot read
identity from it; it falls back to the legacy files only while they are
still in place, and not at all once quarantined. Do not rely on `activate.sh`'s automatic swap-back after the schema
step has run, since it restores the code and not the data.

## Pairing, retiring and re-activating a frame

A frame can be added to a user from the companion console (the Fleet page,
administrators only) or with `fleet_cli.py`. Nothing here deploys anything.

1. **Provision the frame** over USB with `firmware/provision.sh
   <serial-port>`. It prints the frame's MAC and the SHA-256 of its secret.
2. **Register it as pending** on the VPS with
   `$FLEET devices register-pending --mac <mac> --secret-sha256 <hash>
   [--hardware <type>]`. The Pair a frame form only pairs frames that are
   already registered. A frame provisioned with `provision.sh` is registered
   with this command; a blank board prepared from the console is registered
   by the Prepare a frame page instead (see "Preparing a frame from the
   console"). The frame has no owner yet. `$FLEET devices pending-list` shows pending and retired
   frames.

   For a second hardware type, `fleet_cli.py` reads the second-hardware
   switch from its own environment, not from `skypane.env`. Add the
   variable on the command line, or the command refuses the type:

   ```bash
   ssh <ssh-target> "sudo -u skypane env SKYPANE_ENABLE_SECOND_HARDWARE=1 /opt/skypane/venv/bin/python3 /opt/skypane/current/stub-server/fleet_cli.py --state-dir /opt/skypane/state devices register-pending --mac <mac> --secret-sha256 <hash> --hardware seeed-ee04-7in3-spectra6"
   ```

   Run it on the VPS, as the example does through `ssh`: the `skypane`
   user does not exist on a laptop. The switch itself is lifted only as
   described under "Lifting the second-hardware switch".
3. **Power the frame.** On its first wake it shows a pairing code on the
   panel and wakes again every 5 minutes. The panel is redrawn only when the
   code changes: a code is valid for 30 minutes and rotates at the next
   wake after it expires, so about every 35 minutes, roughly 40 redraws a
   day.
4. **Pair it in the console**: Fleet, "Pair a frame", type the code shown
   on the panel and choose the owner. The code is single-use and the guesses
   are throttled. A claimed frame stays white (or on
   its last image) until a poll writes its image; there is no poll-now for
   users.
5. A frame an owner removes from their own account is parked as **retired**
   (it keeps its data and its token and shows a "retired" image); an
   administrator **re-activates** it from the Retired group of the Fleet list.
   The Console has no Retire action of its own. A
   re-activated frame is wiped of its previous owner's data and shows a new
   code. Reassigning a frame to another owner keeps the frame's settings,
   history and gallery (only the owner changes) and removes all of the
   frame's co-managers, each audited.
6. **Hard deletion is CLI-only**: `$FLEET devices remove --mac <mac>` deletes a
   pending or retired frame's row and its pairing directory.

`$FLEET devices assign` behaves like the console reassign: only the owner
changes and the frame keeps its data. Console actions are written to the append-only audit log
(Audit log page). The pairing and mutation throttles and the one-shot flash
messages are kept in memory and reset when the companion restarts.
Disabling a user (console or `$FLEET users disable`) removes the co-managers
of the frames they own, audited once per user; re-enabling does not restore
them.

**Battery history archives.** Re-activating a frame and `$FLEET devices remove`
each first write the
frame's battery history to
`<state>/history-archive/<id>-<UTC time>-<reason>-<suffix>.sqlite.gz` (a gzip
of a consistent SQLite copy; `<reason>` is `reactivate` or
`remove`) and record an Activity row. If the archive cannot be written the
action is refused and nothing changes: no data is wiped, no row is removed.
A frame with no history file writes no archive. Archives are kept
indefinitely, are never read by the application, and ride in every nightly
backup. To look inside one, restore it from a backup if needed, then
`gunzip -k <file>.sqlite.gz` and `sqlite3 <file>.sqlite .tables`. One gap is
accepted: when a retired frame is re-activated, a reading that arrives between
the archive and the move-aside of its directory is in neither the archive nor
the new data.

## Preparing a frame from the console

An administrator can turn a blank board into a registered, pending frame from
the companion console, over USB, without a command line. Nothing here
deploys anything: none of this is started by a workflow in this repository,
and when it reaches the VPS is the owner's decision (see the last paragraph of
this part).

**What you need**

- An administrator account on the companion console.
- A desktop Chromium-family browser (Chrome or Edge) that reaches the console
  over `https`, or at `http://127.0.0.1` for a local run: the page talks to
  the USB port through Web Serial, which other browsers lack. A browser
  without it is told so and nothing else is attempted.
- The board on a USB cable that carries data, not a charge-only cable.
- Every frame already in service **off the cable**. None of them may be
  plugged into the computer you prepare from.
- A published release that carries the three shared boot files (see
  "Per-hardware-type releases" above) and has been imported by a deploy. A
  release without them is not offered, and with none the page says that no
  release can be flashed yet.
- The setting below.

**The one setting: `SKYPANE_DEVICE_BASE_URL`.** It is the `https` address the
prepared frames will call, written to each frame. It is not
`SKYPANE_PUBLIC_HOST`: set it on purpose to the device host the frames should
reach, for example `https://frames.example.org`. It must be an `https` address
of at most 127 bytes in printable ASCII, with no comma, space or double quote;
plain `http` is refused. Put it in `/opt/skypane/skypane.env` by hand, like the
other settings (`sudo -e /opt/skypane/skypane.env`), then
`sudo systemctl restart skypane-companion`: the companion reads the value each
time the page is served, but systemd hands it the file only when the service
starts. `deploy/skypane.env.example` carries the same name and rule, commented
out so that a copied file cannot prepare frames for an address nobody chose.
When the value is unset or invalid the page shows an error that names the
setting and the flow stays off, and no frame is written. The page never
displays the address, and nobody types one in.

**Prepare a frame.** Fleet's primary button, "Prepare a frame", opens the page.
It shows one step at a time, numbered, with Continue between the first two:

1. **Hardware type and release.** Choose the type (each type lists the
   standard battery capacity recorded with the frame) and a release; the
   recommended one is marked. The page fetches the release's files and checks
   each size and SHA-256 and the signature of the app image against the
   release key. A release that fails a check is not used and nothing is
   written.
2. **Plug in the frame.** Plug the board into the computer, press its Reset
   button, then "Connect the frame" and choose its USB port. Nothing is
   written in this step. The page reads the chip, its flash size and its
   hardware address, and refuses a board that is not an ESP32-S3 or has
   another flash size than the type uses.
3. **Check and prepare.** The page asks the server about that address and
   shows the chip, the type and the address. Press "Prepare this frame" once;
   no address is typed back for a new frame. The page writes the three boot
   files, the app image, a fresh enrolment secret, a fresh single-use claim
   token, the device address and, when it is configured, the companion's
   public address, and
   erases the main configuration region of the board (the `nvs` partition,
   where an earlier firmware keeps its settings, a network included). It then
   reads everything back and compares it, and only when every region reads
   back correctly does it register the frame, sending the server the SHA-256 of
   the secret and of the claim token, never either value. Keep the tab in front and the cable plugged
   in until it says "Frame ready".

Nothing else is written: no network name, no password and no static address.
The finished panel shows the type's recorded battery capacity, a "Print the
label" button and the first-contact line. The page keeps no list of earlier
frames.

**What the page refuses, and why.** Whatever it refuses, nothing is written,
the page resets the chip and closes the port, and a board that was running
runs again.

- *A frame that is registered or already pending*, recognised by the server
  from its registered address and checked again when the preparation is
  committed. It is shown as an alert
  that points to "Reset this frame…", and preparation does not replace it.
  Replacing a frame is the job of Factory reset, below.
- *A retired frame.* Re-activate it first (see "Pairing, retiring and
  re-activating a frame").
- *A board that is a different chip or has another flash size* than the chosen
  type.
- *A type that cannot be prepared* (a simulated one) and *no device address*
  set on the server.
- *Too many refused attempts.* Refused attempts are counted per session and
  overall, and a locked caller waits a few minutes before it can try again.

Unlike `firmware/provision.sh` and `firmware/flash-second.sh`, the page has no
check by serial port (`SKYPANE_LIVE_FRAME_PORT`), because a browser is never
told a stable port path, and no address typed back for a new frame. The live
frame is protected by the server's verdict on the chip's address (also
enforced in the commit transaction), by the hard reset after any refusal, by
the board check and by the frames in service not being on the cable. The last of
these is yours: unplug it.

**When a step fails.** Nothing is registered until the page has checked each
region with the chip's own MD5 over the written range, so a failure before
"Frame ready" leaves no record. Unplug the board, plug it in again, press Reset
on it and press "Try again"; each run makes a new secret, so the secret of a
failed run is never reused. If the page says the frame was written but could
not be registered, press "Try again" in the same way. The "Details for support"
area shows the flasher's progress lines and, after a failed write or check, the
library's own error message (never a written byte).

**Several frames in a row.** One board at a time on one cable. "Prepare the
next frame" returns to the connection step and keeps the type and release you
chose.

**The label.** "Print the label" opens the frame's identity label in a new tab.
Print it with the browser's print command at the default size, 62 mm by 29 mm;
only the label is printed. It shows the type, a QR code and a short printed
address, and holds no secret, no pairing code, no hardware address, no name and
no owner. Scan the QR code to check it: it opens the Add a frame page, which
the person who owns the frame uses to pair it. The label is built from the
companion's public address setting (`SKYPANE_COMPANION_PUBLIC_URL`, else
`SKYPANE_COMPANION_HOST`), never from the request, and when none is set the
label page says it cannot be made yet.

**First contact.** A frame prepared by this page carries no network. The
first-contact line therefore reads "Not yet", and the page checks the server
every few seconds for a while to show "Enrolled" (the frame has introduced
itself) and "Seen" once it has polled.

**Handing the frame over (gift frames).** The person who receives the frame
needs an invited account (see "Inviting and managing people") and a phone.
At first power-on the frame opens its own Wi-Fi access point and setup pages:
they choose their network and type its password on the frame's page, which
tries the network before it keeps it. The page's Continue link carries the
claim token to the companion's `/welcome` page (it needs the companion's
public address, written at preparation). There they type their e-mail
address, receive a code by e-mail if they have never signed in (see "E-mail
codes on the getting-started pages"), choose a password and sign in; that
sign-in claims the frame for them and opens the getting-started wizard
(their name, the frame's name, its place, style and colour). A frame that
reaches the server before it is claimed shows a QR code to `/c/<code>`
instead of a pairing code, which leads to the same claim. The claim token
works once: after the claim, or after a Factory reset, it opens nothing.
`ARCHITECTURE.md`, "Getting-started wizard and gift frames", has the design.

### Resetting a frame

Use "Factory reset" to give a frame that is already pending or registered a
new secret over USB: a frame whose secret was lost, a board that is being
handed on, or a frame to start over. It is a row of the frame's own "Frame"
section on its Fleet page; the alert of the Prepare page also links to it with
the type, the release and the chip's address filled in (carried in the part
of the address after `#`, which the browser never sends to the server).

The steps are the same three, and the connection step asks you to unplug the
frames in service first. The differences are in the last step:

- The page shows a warning, and the address read from the chip must be **typed
  back** (any case, with or without colons or hyphens) before the "Reset this
  frame" button works. If you came from the Prepare alert and the chip's
  address is not the one you came from, the page refuses before the server is
  asked.
- The frame gets a new secret and loses its settings, its network included.
- A **registered** frame is also taken off its owner's account: it is detached,
  its co-managers are removed (each audited) and its old token is revoked. It
  becomes a pending frame again with the new secret. Its owner must set it up
  from a phone and pair it again. Its data directory stays on disk untouched;
  pairing it again makes a new device with a new directory. The frame keeps
  only its label id, so a printed label stays valid.
- A **pending** frame's row is replaced with the new secret and a new pairing
  code.
- The audit log records `frame.reset`. For a detached frame it names the
  frame and the previous owner by id and counts the co-managers removed; it
  never holds a secret, a hash, a name or a location.

The page refuses a retired frame, a frame the server does not
know (use Prepare), and a registered frame of another hardware type than the
one chosen (choose its own type). Resetting several frames in a row never locks
the page: an expected verdict is not counted against the throttle, and the
reset page has a throttle of its own.

**Status.** The browser tests run the flow against a simulated chip: they
prove the page's logic and the bytes it writes, not the timing of a real board
or a real USB cable. No session on real hardware is recorded in this
repository.

**Deploying.** No workflow in this repository deploys the Prepare and Reset
pages, the frame sets or the setting, and nothing here starts one. The code
reaches the VPS only through the manual production deploy ("Production
deploy (started by hand)"), and when that happens is the owner's decision.
The pages need that deploy, a published release with the boot files, and the
setting above; without the setting they show an error and write nothing.

### Per-frame screen calibration

A frame can carry its own visible window: four counts of hidden pixels (left,
top, right, bottom) read on a calibration screen, set during the Prepare step
or from the frame's Console page. It is for administrators only and every
change writes a "Frame calibration" audit line with the old and the new
counts. A hardware type's window stays the default; "Back to the type's
window" removes the frame's own. A type that draws on the whole screen (the
13.3 inch frame) never takes one and shows no control.

**Where it lives.** In the `meta` table of `fleet.db`, keyed by the frame's
MAC address so it survives pairing, reassignment and a factory reset:
`frame_window:<mac>` holds the four integers, and `frame_calibration_until:<mac>`
exists only while the calibration screen is asked for or shown. There is no
schema change and no migration (the schema stays at 5), and the backups keep
their shape.

**The calibration screen.** It is asked for from the Console, then drawn at the
frame's next wake. It ends by itself 30 minutes after the frame first fetched it,
a request that no frame fetched lapses after the longest wake interval plus
30 minutes, and meanwhile the frame's sleep is capped at 60 seconds. A hold (display
off, quiet hours, empty battery) keeps priority over it.

**Before deploying, on the VPS** (nothing is assumed about the production state):

1. The count of keys is zero before any use:
   `python3 -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute(\"SELECT COUNT(*) FROM meta WHERE key LIKE 'frame_window:%' OR key LIKE 'frame_calibration_until:%'\").fetchone()[0])" /opt/skypane/state/fleet.db`
   prints `0`.
2. Note the `fleet ok=` count of the last poll (`journalctl -u skypane-poll -n 20`).
3. No Prepare or Reset is in progress on the Console.
4. The 7.3 inch type is enabled as it is today: the calibration controls appear
   only for a frame whose type takes a window.

**After deploying:** the `fleet ok=` count is unchanged, the Console raises no
frame-not-responding anomaly, and both frames show the screen they showed before.

**The order that matters.** The release that draws the calibration screen and
caps the sleep must be live before any control is used. The manual whole-repository
deploy guarantees it. Nothing here starts a deploy; that stays the owner's decision.

**Rolling back.** Finish any calibration screen first (Finish on the frame's page, or
delete its `frame_calibration_until:<mac>` key) and wait one poll cycle: an older
release ignores the record and would leave the rulers on the glass until the frame's
next screen change. A frame's margins are plain data that an older release ignores;
deleting its `frame_window:<mac>` key returns it to its type's window in any release.

### Per-frame profile

Every frame has a profile chosen by an administrator: Photo, Plane or Both (Both
is for early testers). It is picked in the first step of Prepare (required, no
default) and changed from the Profile row of the frame's Console page, after a
confirmation. Each preparation names it in its "Frame prepared" audit line, and
each change writes one "Profile changed" line with the old and the new value; a
change keeps the frame's settings and history. A frame that shows photos joins no
polling zone, costs no ADS-B request and keeps the image it already has; its
owner sees Home alone, drawn as an empty photo card.

**Where it lives.** In the `meta` table of `fleet.db`, keyed by the frame's MAC
address so it survives pairing, reassignment, a factory reset and retirement:
`frame_profile:<mac>` holds the plain word `photo`, `plane` or `both`. A frame
without the key, or with any other value, is a Plane frame in every reader, which
is what every frame was before profiles. A Both frame reads which of the two it
draws from the optional `display_mode` key of its `device_config.json` (absent
means plane; no page writes it yet). There is no schema change and no migration,
and the nightly backup carries the key inside `fleet.db`.

**Reading it on the VPS** (read-only):
`python3 -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute(\"SELECT COUNT(*) FROM meta WHERE key LIKE 'frame_profile:%'\").fetchone()[0])" /opt/skypane/state/fleet.db`
prints how many frames carry a profile. Change a profile from the Console, which
audits it, never by hand.

**During a deploy.** An administrator who has Prepare open while a release that
asks for the profile goes live must reload the page: the old page's commit sends
no profile, so it is refused with nothing written, and can be retried after the
reload.

**Rolling back.** An older release ignores the key: every frame is drawn as a
Plane frame again, so a Photo frame starts showing planes at its next wake until
the release comes back. Deleting a frame's `frame_profile:<mac>` key returns it to
Plane in any release.

## Ship the code

From your laptop, from the repository root:

```bash
deploy/deploy.sh ubuntu@<vps-ip>
```

Re-run this any time `server/`, `stub-server/`, `companion/`, `deploy/`, or
`server/data/runway3.json` changes. `deploy.sh` ships exactly the committed
tree at the current git SHA (`git archive`, no local edits, no untracked
files, never `state/`, `.venv/` or `skypane.env`, and no tests or test
data: every `test_*.py`, every `conftest.py`, every `tests/` directory,
`server/fixtures/` and `companion/testdata/` stay in the repository, where CI
runs them) into
`/opt/skypane/releases/.incoming-<sha>/` and then runs that release's own
`deploy/activate.sh <sha>` on the VPS as root, which does everything else:

- Stages the release into `/opt/skypane/releases/<sha>/` (root-owned,
  read-only to everyone else), byte-compiles it, and re-installs
  `server/requirements.txt` only if its hash changed since the last
  deploy.
- Renders SkyPane's own site file, `/etc/caddy/sites/skypane.caddy`, from
  `SKYPANE_PUBLIC_HOST`/`SKYPANE_COMPANION_HOST` in `skypane.env` and
  validates the whole host config with it (`caddy validate`); then stages
  every `deploy/skypane-*.service`/`.timer` unit and the backup gate in
  leading-dot directories beside their destinations. A failure in either
  step ends the deploy before the database is touched.
- Backs up the state directory (the same archive as the nightly job), then
  runs `python3 -m server.fleet_migrate --dry-run` and `python3 -m
  server.fleet_migrate` as `skypane`, in that order, only after the steps
  above and **before the swap**. Any non-zero exit aborts the deploy with
  the previous release still current. The migration is idempotent. See
  "Fleet database" below. It brings `fleet.db` to schema 8, which the
  previous release cannot open (see "Schema v8 and rollback"), so nothing
  that can fail is placed after it except the move of the staged files
  into place, `daemon-reload`, `enable`, the swap and the restarts.
- Moves the staged units and gate into place (**the units are installed on
  every deploy of a new sha**, not just the first one, and the site file
  whenever it differs, so they can never silently drift from the code that
  shipped them), atomically swaps `/opt/skypane/current` (a symlink) to point at the new
  release and restarts `skypane-byos`/`skypane-companion`/
  `skypane-poll.timer`.
- Re-running for the sha that is already `current` does not extract or swap
  the release and installs no units, but repeats every other step above
  (requirements check, byte-compile, smoke test, firmware import, Caddy
  validation, backup, dry run and migration) before it restarts and probes.
- Probes the `systemctl is-active` state of `skypane-byos.service`,
  `skypane-companion.service`, `skypane-poll.timer` and `caddy.service`
  (not the backup timer, and not the result of the last poll run) plus a loopback and an
  HTTPS-through-Caddy request for both the device and companion
  endpoints (checking for the `Strict-Transport-Security` header too).
  The device endpoint answers 401 to a request without credentials
  before it looks at `fleet.db`, so that request cannot tell a healthy
  release from one that refuses every frame. The probe therefore also
  runs the new release's `stub-server/byos_server.py --check-fleet` as
  `skypane`: a read-only mode that starts no server, prints one status
  line (`fleet.db ok`, `fleet.db absent`, or `fleet.db fault` and the
  error class, for example `FleetDbTooNew`) and exits 0 only when the
  device server can serve frames from `fleet.db`. A non-zero exit fails
  the probe like any other failure.
  If any probe fails within 30 seconds, it automatically swaps `current`
  back to the previous release, reinstalls that release's units, restores
  the previous `sites/skypane.caddy` (the host Caddyfile is never
  touched), restarts and re-probes, prints the failing unit's last 50
  journal lines, and exits non-zero — so a bad deploy never leaves the
  broken code running, and the CI job goes red. The rollback does not
  undo the database migration, so it then runs the previous release's
  read-only `python3 -m server.sqlite_migrations report` as `skypane` and,
  when the `fleet.db` line reads `newer`, prints that `fleet.db` is newer
  than that release and that it refuses every frame until `fleet.db` is
  restored from the nightly backup (see "Schema v8 and rollback"); when
  the report cannot run it says the check could not be made.
- Prunes old releases, keeping the 5 most recent (`current` and the
  previous release are never pruned, even if that leaves more than 5).
- Before any of the above, checks that `deploy/provision.sh` has already
  run on this box (`skypane.env` exists, the venv has a `python3`, and
  `/var/lib/skypane-backup/{archives,pulled}` exist) and that the host
  Caddyfile carries the `import sites/*.caddy` line with
  `/etc/caddy/sites/` present — refusing to touch anything if not.

**Manual rollback:** normally you don't need one — a failing deploy rolls
itself back automatically. Both rollbacks swap the code only. Once a
schema step has run, the previous release cannot open `fleet.db` and
the way back is a nightly archive taken before that deploy (see "Retiring
the legacy files (owner runbook)"). To deliberately revert to an already-deployed,
already-probed-good release (for example, a behavioural regression only
noticed after a deploy that itself probed fine), point `current` at it
directly and restart:

```bash
ssh ubuntu@<vps-ip> 'ls -1t /opt/skypane/releases | head -5'   # pick the sha to roll back to
ssh ubuntu@<vps-ip> "sudo ln -sfn releases/<previous-sha> /opt/skypane/current \
    && sudo systemctl restart skypane-byos skypane-companion skypane-poll.timer"
```

## Production deploy (started by hand)

Production is deployed by the "Deploy to production" workflow
(`.github/workflows/deploy.yml`), started by the owner only:

```bash
gh workflow run deploy.yml --ref main -f confirm_sha=<first 7 characters of the tip of main>
```

or Actions, Run workflow, branch `main`. A merge to `main` never deploys.

The workflow fails (it never ends as a green skip) when it is started from
a ref other than `main`, when `confirm_sha` is not the first 7 characters
of the tip of `main`, when the commit is not the tip of `main`, or when the
CI check "Lint, test, coverage, attribution" is absent or not successful
for the commit. A tip that touched only Markdown, `.planning`, `.claude`,
LICENSE or 3D model files under `hardware/cad` has no CI run; pass the
optional `ci_sha` input (the full SHA of the commit whose CI run counts)
and the workflow accepts it if no shipped path differs between that commit
and the tip. That comparison covers the whole `server`, `stub-server`,
`companion` and `deploy` trees, tests included, so it is stricter than the
release itself.

### Which commits start CI

Every change runs the whole suite (every shard, the browser tests, the
executed-test floor and the skipped ceiling) except a
change that touches only Markdown, `.planning`, `.claude`, LICENSE or the
3D model files (`.stl`, `.blend`, `.glb`, `.3mf`) under `hardware/cad`;
that starts no CI run at all. No job has a path condition, so a run that
exists is always the whole run, and the aggregate check "Lint, test,
coverage, attribution" reports on every run that exists.

- Coverage is measured on pushes to `main` and on `workflow_dispatch`
  runs only. A pull request runs every test, with the same shards, the same
  JUnit files and the same totals gate, but without coverage tracing
  (`SKYPANE_COVERAGE=off` in `scripts/run-all-tests.sh`), and its aggregate
  check skips the coverage-data steps and writes "coverage: not measured on
  pull requests; measured on main" to the job summary. A pull request is
  therefore not checked against the coverage floor: a drop shows up as a red
  "Lint, test, coverage, attribution" on `main` after the merge, and the
  deploy guard above then refuses that commit until a later commit on
  `main` brings the floor back.
- The exclusions under `hardware/cad` are by file type: any other file
  added there (a script, a config) runs CI.
- Markdown files that tests read, such as `COMPLIANCE.md` and
  `firmware/SIGNING.md`, are excluded like all Markdown, as before; only
  `deploy/README.md` and the `VENDOR.md` files are re-included.
- GitHub evaluates a path filter against at most the first 300 changed
  files of a push or pull request, so a change set larger than that is
  decided on that sample. `workflow_dispatch` starts the whole suite by
  hand.
- A tip with no CI run is deployed by passing `ci_sha`.

Every deploy imports the published firmware releases (the `Download
firmware releases` step), and the import is idempotent, so a firmware-only
deploy is simply a deploy of the unchanged tip.

The deploy job runs in the `production` deployment environment. The three
secrets `DEPLOY_SSH_PRIVATE_KEY`, `DEPLOY_HOST_KEY` and `DEPLOY_SSH_TARGET`
belong in that environment, and a required reviewer on it makes every run
wait for an explicit approval. An environment job still reads repository
secrets, so the workflow keeps working before the move below.

**Owner-side steps (repository settings, once):**

1. Settings, Environments: open the `production` environment, or create it
   with that exact name if it does not exist.
2. Make sure all three secrets above are in the environment (a secret value
   cannot be read back from GitHub; a lost private key is replaced by a new
   key pair and a new `authorized_keys` line on the VPS).
3. In the environment's protection rules, enable Required reviewers and add
   yourself, and restrict Deployment branches to `main`.
4. Only then delete the three repository-level copies of the secrets, so a
   workflow on another branch can no longer read them.
5. Start one deploy and confirm it pauses for approval before the key is
   loaded.

**What this does and does not protect.** The confirmation is an
anti-accident control, not access control. Until step 4 is done, any
workflow on any branch can still read the repository-level secrets; after
it, only a run approved on the environment can. A dedicated deploy key used
only by this workflow limits the blast radius and can be revoked by
deleting one `authorized_keys` line on the VPS. The break-glass route is
running `deploy/deploy.sh` from the owner's laptop with a locally held key,
which involves no GitHub secret.

## Firmware releases (OTA)

Signed firmware images reach the VPS only through the manual production
deploy, never any other path:

1. A `fw-vMAJOR.MINOR.PATCH` tag on `main` makes
   `.github/workflows/firmware-release.yml` build both boards and upload
   the unsigned images (run artifact `fw-unsigned-<tag>`). CI holds no
   signing key and publishes nothing.
2. The owner signs and publishes on the Mac with
   `scripts/fw_publish_signed.py <tag> --key-file <path>` (run it with
   `--dry-run` first; see "Releasing (signing on the Mac)" in
   `firmware/SIGNING.md`). It publishes the GitHub Release
   (`skypane-<tag>.bin` + `release.json`, content-addressed by SHA-256,
   and the typed assets below) and offers to start the deploy. The deploy
   is `.github/workflows/deploy.yml`, started by hand as described in
   "Production deploy (started by hand)". A firmware release occupies the
   next version number permanently: the registry refuses lower build
   numbers and is never pruned.
3. When the deploy runs, the `Download firmware releases` step lists every
   `fw-v*` GitHub Release and downloads each one's image and manifest
   into `firmware-releases/<tag>/`. `deploy.sh` ships that whole
   directory to the VPS (`SKYPANE_FIRMWARE_DIR=firmware-releases`)
   alongside the code archive, and `activate.sh` imports every release
   with `server.firmware.cli import-dir` — as the `skypane` user, before the
   `current` symlink swap — into `/opt/skypane/state/firmware/`. A
   release whose bytes do not match its own manifest fails activation
   before the swap, leaving the previous release serving.
4. The import is idempotent: an ordinary code-only deploy (no new tag)
   still re-downloads and re-imports whatever is already published,
   prints `exists <tag>` for each one, and changes nothing. Nothing
   ever prunes `/opt/skypane/state/firmware/` — every release is kept
   forever — and `byos_server.py` serves each image at
   `GET /fw/<sha256>.bin`, content-addressed against the registry.
5. After import, a release is merely **available** (the companion
   Update page's "Available" state) — nothing installs it
   automatically; an operator or the device owner still chooses
   Install from the companion.

### Per-hardware-type releases

The tag, CI build, reviewed deploy and `import-dir` channel above is
unchanged for every hardware type; there is no web upload of binaries.
What changed is what a release carries:

- `release.json` names the `hardware_type` the image is built for and
  its `build` (a single integer derived from the tag, so `fw-v1.10.0`
  ranks above `fw-v1.9.0`). Only legacy-type manifests for tags up to
  `fw-v1.0.2` may omit `hardware_type`.
- The original EE02 type keeps its layout exactly:
  `<tag>/skypane-<tag>.bin` plus `<tag>/release.json`, stored in
  `firmware/registry.json`.
- Every other type adds `<tag>/skypane-<key>-<tag>.bin` plus
  `<tag>/release-<key>.json` in the same tag directory and is stored in
  its own `firmware/registry.<key>.json`. An older importer (for
  example the one in a rollback release) does not know these files and
  ignores them.
- `import-dir` visits tags in ascending build order, not name order, so
  the per-type monotonic build check cannot refuse a lower build
  because of directory sorting. A new release whose build is not above
  the type's newest published build is refused at publish time;
  scheduling an older, already-published release (at or above the
  floor) stays possible from the Update page. A name that is not a
  release tag is reported and sorted last.
- One bad item never stops the others, and an item that is already
  registered is reported without blocking the deploy.
- A release published since `fw-v1.0.4` also carries
  `bootloader-<tag>.bin`, `partition-table-<tag>.bin` and
  `ota_data_initial-<tag>.bin`, shared by every hardware type. The deploy
  downloads them only when all three exist, and `import-dir` stores them
  as an immutable frame set per type and tag after checking the bootloader
  header, the partition table and the ota_data image (no signing key is
  involved). A tag without the three files, or with an incomplete set, is
  imported as before; a refused set fails the deploy only for a tag that
  was not registered before it.
- Those three files are what the console's Prepare a frame page writes to a
  blank board next to the app image (see "Preparing a frame from the
  console"). The deploy's download step takes the three names from
  `scripts/fw_release_assets.py`, which prints them only when all three
  exist and at least one app pair is wanted; the same `import-dir` step
  stores them, in a state document of their own,
  `firmware/frame-sets.json`, with the files under
  `firmware/frame-set/<sha256>.bin`. A set is immutable per type and tag
  (a different set for a registered tag is refused), and an older importer
  ignores the files. A release without a complete frame set stays available
  for over-the-air updates but is not offered by the Prepare page.

The first time a type's registry is rewritten in the new format the
previous file is kept beside it as `registry.json.pre-fleet`.

Before the first deploy of this change, list what is published and
confirm that no non-bench release is out of version order (a later
published release with a lower version than an earlier one would make
the new build check refuse later tags):

```bash
ssh ubuntu@<vps-ip> "sudo -u skypane /bin/sh -c 'cd /opt/skypane/current && exec /opt/skypane/venv/bin/python3 -m server.firmware.cli --state-dir /opt/skypane/state list'"
```

Check a file against a hardware type with the same parser publishing
uses, without writing anything (the file must be readable by the
`skypane` user):

```bash
ssh ubuntu@<vps-ip> "sudo -u skypane /bin/sh -c 'cd /opt/skypane/current && exec /opt/skypane/venv/bin/python3 -m server.firmware.cli check-image --hardware-type <key> <path-to-file.bin>'"
```

`list` and `import-bench` also take `--hardware-type <key>` (default:
the original EE02 type). With only that type holding releases, `list`
prints one line per release as before; with others it prints a
`[<key>]` heading per type, and `list --hardware-type <key>` shows one.

The firmware store lives under `/opt/skypane/state/firmware/`, so it
is included in the nightly backup's allow-list alongside `fleet.db`
and `gallery/` (see "Backups" below) — each archive grows by roughly
1 MB per kept release, since every release stays forever.

List what is published on the VPS directly:

```bash
ssh ubuntu@<vps-ip> "sudo -u skypane /bin/sh -c 'cd /opt/skypane/current && exec /opt/skypane/venv/bin/python3 -m server.firmware.cli --state-dir /opt/skypane/state list'"
```

`-m server.firmware.cli` only resolves from the release directory, and
the `ubuntu` user cannot `cd` into `/opt/skypane/current`, so the `cd`
has to run inside the `skypane` user's shell, as above.

Two different hostnames are involved when you check the firmware by
hand. The device-protocol (byos) hostname, `<public-host>`, serves the
display endpoint and `GET /fw/<sha256>.bin`; the companion hostname,
`<companion-host>`, serves the Update page. They are different names, so
a device-side check such as fetching a firmware image goes to
`<public-host>`, never to the companion name.

`import-bench --file <bin> --version <v>` publishes one locally-built
bench image (marked `bench=True`, with a generated
"Bench image (not a release)" note) — reserved for the hardware
session, never run by a deploy. Add `--hardware-type <key>` to publish
it for another type; bench images are exempt from the build check.

#### Typed release assets and the production switch

Only the type's own key appears in these names. The second hardware
type's key is `seeed-ee04-7in3-spectra6`; the first type's pair keeps
its original names.

| Type | Image | Manifest |
|------|-------|----------|
| first type (legacy names) | `skypane-<tag>.bin` | `release.json` |
| every other type | `skypane-<key>-<tag>.bin` | `release-<key>.json` |

The deploy job's download step asks `scripts/fw_release_assets.py` which
asset names to fetch for each `fw-v*` release: the legacy pair plus every
typed pair whose key matches `[a-z0-9-]{1,64}`. Nothing else is
downloaded, and a release that carries only the legacy pair is
downloaded exactly as before.

A second hardware type is available to the running servers only when
`SKYPANE_ENABLE_SECOND_HARDWARE` is set to exactly `1` in the production
env file. `activate.sh` reads that one line from
`/opt/skypane/skypane.env` with its own strict parser (the file is never
sourced) and forwards the switch to the `import-dir` step, which runs as
the `skypane` user, only when the value is exactly `1`. An absent,
empty, `0`, `true`, quoted, commented or otherwise different value
means closed.

While the switch is closed, `import-dir` skips every typed release of
that type, exits 0 and prints one notice per skipped release on stderr:

```
skipped <tag> [<key>]: hardware type not available here
```

That notice is expected and not an error: the release stays published
on GitHub and is imported by a later deploy once the type is available.
A typed item with a malformed key, or one that names the legacy key, is
still a failure.

Status: the first typed release is not yet published, and the switch is
closed in production. Nothing in this repository changes that by itself.

#### Lifting the second-hardware switch

The switch is lifted only by the owner, after written confirmation that
the second board has been measured on the bench and the owner accepts
serving it. There is no agent step and no automated job for these steps,
and none may be added to a workflow: no agent performs them.

1. Get the owner's written confirmation and keep it with the release
   records.
2. On the VPS, edit the production env file by hand
   (`sudo -e /opt/skypane/skypane.env`) and add the line
   `SKYPANE_ENABLE_SECOND_HARDWARE=1`, with no quotes and no trailing
   space.
3. Restart the services that read it: `skypane-byos`,
   `skypane-companion` and the poll units (`skypane-poll.service` and
   `skypane-poll.timer`).
4. Run one deploy through `workflow_dispatch` of `deploy.yml` (see
   "Production deploy (started by hand)": run it on `main` with
   `confirm_sha`; there is no approval step).
   The deploy job downloads every published release again and
   `import-dir` now imports the typed releases published earlier, which
   it had skipped while the switch was closed. Restarting alone does not
   import them.
5. Check with `server.firmware.cli list` (see above) that the typed
   type now lists its releases, and that no `skipped` notice remains
   for it in the deploy log.

To close the switch again, remove the `SKYPANE_ENABLE_SECOND_HARDWARE`
line (or set it to anything but `1`), restart the same services and deploy once more. Releases already
imported stay in the state directory and nothing is deleted.

### Recommended release, pause and breaker

This part is the operator's guide to the update policy. Importing a release
(above) only makes it **available**. A frame follows a release on its own
only after an administrator **promotes** it as the recommended release of
that frame's hardware type, on the fleet release policy page (the "Release
policy" entry of the console navigation, also reached by the "Fleet release
policy" row under "For all frames" on a frame's Versions view in Fleet, at
`/console/versions` on `<companion-host>`). The administrator's own explicit
install or revert, on the Releases page, is a separate path and stays as it
was.

**Nothing in this change deploys anything.** No workflow is triggered and no
host is touched by merging it. The production deploy waits for the
baseline-measurement gate that is still open, or for the owner's explicit
release. When that deploy happens, the registry keeps working as it is: a
fresh deploy recommends nothing, so no frame
installs anything it was not offered by an administrator's schedule.

#### Order for a new firmware release

1. Publish and deploy the release as described above. It is imported as
   available and no frame is offered it. A type with no promoted release
   gives its frames no automatic offer at all, and that is the state on the
   day the policy first ships: nothing is recommended for any type.
2. Install it explicitly on a frame of the second hardware type first, then
   on the other frames, from the Releases page (an explicit install keeps
   ignoring quiet hours, as before, but a frame reporting a battery reading
   below 3700 mV on that request is not offered it until a later poll reads at
   least 3700 mV; an unknown reading does not hold it).
3. When both are healthy, promote the release for each type on the Versions
   page: "Promote". The owner note is the release's first note, shown as it
   is; it cannot be edited there. Frames set to Install automatically take
   the release at their next allowed wake (outside quiet hours, with a
   battery reading of at least 3700 mV on that request); frames set to ask
   first show it on their Frame settings page and wait for their owner to
   press Install.
4. Follow the rollout card ("Rollout in progress", with frames up to date,
   waiting and in error). Promotion is per hardware type: promote the second
   type only when you decide to.

#### The brakes

- **Pause** stops offers of one release for one type through every path,
  also for frames that already received the offer. A paused release cannot
  be promoted. **Resume** brings the offers back; "Resume and clear the
  failures" also clears the early-failure evidence and every frame's
  attempts on that release.
- **Cancel promotion** returns the type to "nothing recommended"; frames keep
  what they run.
- **Critical** lifts only the ask-first wait of a frame whose owner chose
  to be asked. It never reaches a frame in quiet hours, never a frame whose
  battery reading is below 3700 mV on that request (or missing), and never a
  paused release or a frame that used its attempts.
- **Attempts**: a frame gets 3 counted attempts per release. A frame that
  used them is listed under "Frames in error" with the version it runs and
  `3/3 attempts`; **Retry** gives that one frame its attempts back on that
  release and no other frame's.
- **Breaker**: when frames of two different owners of one type report an
  early failure or a rollback of the same release within 72 hours of its
  promotion (or of the administrator's schedule of it), the release pauses
  itself. The owner is the one the fleet database records for the frame
  (co-managers are not owners); a frame the fleet database does not know
  counts as an owner of its own. Every counted failure token counts, download failures included.
  One frame's failures, or those of one owner's frames, never pause the
  release for the type, they only stop each frame after its own attempts.
  With a single owner the breaker cannot trip. The page says "Paused
  automatically" with the number of owners. Read the failures before
  resuming: Resume clears the evidence, so a release that still fails trips
  the breaker again only after failures from two owners.

#### Reading Frames in error

The block lists, for each hardware type, only the frames that used their
three attempts on a release they do not run. Each row names the frame (a
link to its Versions view), the version it still runs and `3/3 attempts`.
A frame still waiting for its owner, or one with attempts left, is not
listed. After finding the cause (see the frame's Versions view for its last
installation), press Retry on that row.

#### Before a deploy, and after a rollback

- **Check for an active schedule.** On the Releases page, a type with an
  update shown as scheduled or installing means an administrator's install is
  in progress. Deploying then gives every frame 3 fresh attempts on it,
  because attempts are now counted per frame and release instead of per
  schedule. Prefer to wait until the install ends, or accept the extra
  attempts.
- **Rolling back to the previous server release** (see "Rolling back") is
  safe for frames and has these consequences: the previous release ignores
  the policy object and drops it on its next registry write, so the
  recommended pointer, every pause, the breaker's evidence and each frame's
  history are lost. A pause that coincides with the scheduled release is the
  one that matters: the schedule is offered again to every frame, paused or
  not. An owner's "ask first" choice and accepted version are dropped on the
  next save of that frame's settings, so the frame reads as automatic again.
  Every loss leaves frames with no automatic offer, and a schedule can fail
  type-wide again because the previous release counts attempts per schedule.
  After rolling forward, open the Versions page again, check what is
  promoted and paused, and ask the owners who had chosen to be asked first to
  check their choice before you promote anything again.
- The registry and each frame's configuration only ever gain keys: the
  recommended pointer and the policy object are never written while empty,
  an untouched frame keeps its bytes, and the policy holds at most 64
  releases and 512 frame rows per release.
- The policy rows are keyed by the frames' device addresses, which makes the
  registry private state. Pages and logs never show them; do not paste a
  registry document into a public issue.

### Fleet-wide airline names and artwork

The airline vocabulary is one per fleet. `manual_resolutions.json` (names
given by hand), `airline_name_overrides.json` (renamed built-in airlines) and
`airline_default_types.json` (default aircraft type) live once, in the state
root, and every frame's editor and poll cycle reads that one file. Uploaded
artwork is fleet-wide too: every picture lives once, in
`<state root>/illustration_overrides/<key>.png` (per-type pictures
`<key>-<slug>.png` included), and the poll render path, the Airlines editor,
the previews, the upload and delete routes of every frame all read and write
that directory.

Earlier releases kept a copy of these files per frame under `devices/<id>/`
and merged them into the root at deploy time. That merge no longer exists:
`fleet_migrate` prints no `airline names:` or `artwork:` line, writes no
`airline_registry_migration.json`, `illustration_migration.json` or
`illustration_conflicts/`, and a per-frame copy is neither read nor archived.
A copy that is still on disk is reported by the nightly backup as
`not in include list: devices/<id>/<name>` until it is moved aside by
`server.retire_legacy_state` (see "Retiring the legacy files (owner
runbook)"); the moved copies are archived under `retired-legacy/`. The older
marker files and `illustration_conflicts/` stay in the backup lists while
they exist. The quarantine step refuses to move a registry copy unless
`airline_registry_migration.json` is in the state root, and a picture
directory unless `illustration_migration.json` is: without the marker the
copy may never have been merged.

### Default aircraft types without a picture

An airline's default aircraft type is only accepted for a type the airline has
a picture for (built in or an upload). Defaults stored before that rule are
cleared once by `server.fleet_migrate`, in the same backup, dry-run and
real-run steps as the rest.

- **Reading the log.** Lines start with `airline default types:`. `would clear
  N` (dry run) or `cleared N` (real run), then one `<airline key>: <type>` line
  per entry; `airline default types: nothing to do` when none lacks a picture or
  the run already happened. The dry run judges the fleet root as it is.
- **Nothing is lost.** Each cleared entry is first appended to
  `airline_default_types_cleared.json` (airline key, type, source, time) in the
  state root; `airline_default_types_migration.json` marks the run and is
  written last. Both are in the backup. Only a run that clears something writes
  anything.
- **After a deploy.** Check the log for the two lines, open the Editor and see
  that the cleared airlines show no default type, and read the archive file to
  restore any entry on purpose (upload the type's picture first, then set it).

### A default type for every airline with pictures

An airline has no picture of its own: its pictures are its aircraft types' (the
older `{airline}.png` counts as the picture of its airframe type) and one type
is its default, the picture shown for a type it has none of. After the clearing
above, the same run (`server.plane.fleet_set_defaults`, called by
`server.fleet_migrate`) gives every airline that has pictures and no default
type one, by fixed rules and without any Editor choice: (a) a legacy picture
with a known airframe gives that type; (b) otherwise one typed picture gives
that type, several give the most seen type across all frames, a tie or no
sighting the first type code alphabetically; (c) a legacy picture of an unknown
airframe gives the most seen typed picture, or the airline is reported
`unresolved`; (d) an airline with no picture gets nothing. Sightings are the
`runway_events` of the root and of every frame, read-only.

- **Reading the log.** `airline default types: would set N` (dry run) or `set
  N`, then one `<airline key>: <type> (rule a|b|c)` line per entry, then
  `airline default types: unresolved M` and one `unresolved <key>: <reason>`
  line each; `airline default types: nothing to do` once the run has happened
  (the clearing prints its own `nothing to do` line too). Expect about forty
  `rule a` lines on the first deploy: every built-in airline gets its airframe.
  The dry run judges the fleet root as it is; it does count the defaults the
  clearing is about to remove as gone.
- **Nothing is lost.** Every default set is first appended to
  `airline_default_types_set.json` (airline key, type, rule, time) in the state
  root; `airline_default_types_set_migration.json` marks the run and is written
  last. Both are in the backup. Nothing visible changes on a frame except for an
  airline whose chosen default now wins; a default the owner clears later is not
  set again, the airline's legacy picture still being its effective default.
- **After a deploy.** Check the `set` and `unresolved` lines, open the Editor:
  each airline shows its type rows with the default marked; handle the
  `unresolved` airlines by choosing a default in the Editor.

## Backups

A nightly systemd timer (`skypane-backup.timer`, 03:15 UTC,
`skypane-backup.service` running as `skypane`) archives
`/opt/skypane/state` into `/var/lib/skypane-backup/archives/`. It takes a
consistent online copy of `history.db`, `fleet.db` and `metrics.db` (the server-level counters the Console System view reads) with SQLite's own backup API
(never a raw copy of the live `-wal`/`-shm` files), and copies everything
else that cannot be regenerated from an **include list** — device
tokens, device/colour/calendar/manual-resolution config, the airline
name overrides, default aircraft types, AI-suggestion cache and the migration markers, the calendar
secret, uploaded illustration overrides (and the `illustration_conflicts/` archive and its marker, while they exist), the `retired-legacy/` quarantine directory, the poll enrichment cache, and
`gallery/` (the last ~25 rendered panels — kept for the visual history). Regenerable or short-lived files (`panel.bin`, theme and frame preview caches, the shared route
cache, the ADS-B request ledger, the check-interval experiment file, Caddy's access log) are excluded. An unlisted top-level file in `state/` is
logged as drift rather than silently skipped or silently included. Each
run writes a checksummed `skypane-state-<UTC timestamp>.tar.gz` and keeps
the newest 14 on the VPS.

**What the archive covers and misses.** The "Persistent state" section of
`ARCHITECTURE.md` lists every store with its owner and whether it is archived.
Deliberately outside the archive: `skypane.env`, the firmware signing key, the
Caddy configuration and certificates, and the `caddy-access.log` files. The
security review of these files is the security audit (`66-AUDIT.md`).

**Per-device directories.** Every frame lives in
`<state_dir>/devices/<id>/` (id: `d_` plus 8 lowercase hex characters). The backup archives each `devices/<id>/` entry under the same path in
the archive: `device_config.json`, `poll_state.json`, `battery_state.json`,
the calendar and colour files,
`gallery/` and a WAL-safe snapshot of `history.db`. It does not archive
`panel.bin`, `img/`, lock files, temp files, WAL/SHM files or symlinks. A
directory under `devices/` with a malformed name, or an unexpected file
inside a device directory (a leftover per-frame airline registry file or
`illustration_overrides/` copy, for example), is logged as drift until
`server.retire_legacy_state` moves it into `retired-legacy/`. Restoring an archive into an
empty directory recreates every `devices/<id>/`.

**Rollback caveat (schema).** The previous release cannot use the current
state: a release built for an older schema refuses `fleet.db` at schema 8,
and a release from before schema 5 also expects the legacy identity files
and the per-frame airline copies that this release no longer keeps in step,
and ignores `devices/` and the `timezone` key. Putting it back therefore
means restoring a nightly archive taken before the deploy that raised the
schema (see "Retiring the legacy files (owner runbook)" and "Restore"); whatever
was written afterwards is lost.

**The off-box copy is pulled, not pushed.** A dedicated `skypane-backup`
system user (never a member of the `skypane` group, so it can never write
live state) authenticates only through one SSH key restricted to a forced
command (`deploy/backup/backup_gate.py`, installed via
`deploy/backup/install-backup-key.sh`) that answers exactly three verbs —
`list`, `get NAME`, `ack NAME` — over the archives directory. It is not
rsync: a small, self-auditable Python dispatcher is easier to reason
about than trusting an rsync server-arguments allow-list (`rrsync`) with
an rsync client whose exact protocol behaviour on macOS is unverified.

Your Mac pulls nightly via a launchd LaunchAgent
(`deploy/backup/mac/install-launchagent.sh <user@host> <private-key-path>`,
installed once — see "Restore" below for the full checkpoint). It fetches
only archives it doesn't already have, verifies each against the checksum
the gate reported, keeps the 30 newest plus one per calendar month for 12
months, and acknowledges the newest successfully verified archive — which
writes `/var/lib/skypane-backup/pulled/last-pull` on the VPS, the
freshness marker `SKYPANE_OFFBOX_MARKER` in `skypane.env` points at.
Useful commands: `launchctl kickstart -k gui/$(id -u)/com.skypane.backup-pull`
to run it immediately, and `tail -f ~/Library/Logs/skypane-backup-pull.log`
to watch it.

**Protecting the off-box copy at rest.** The archives are plain
`.tar.gz` files that hold device tokens, enrolment hashes, calendar feed
addresses and fleet e-mail addresses, so the Mac that stores them must have
full-disk encryption (FileVault) turned on. The pull client can enforce
this: add the line `REQUIRE_DISK_ENCRYPTION=1` to
`~/.config/skypane/backup.conf` and the pull refuses to run, before
fetching anything, unless `fdesetup status` reports "FileVault is On". It
is off by default, so existing installs behave exactly as before.
Owner-side steps: turn FileVault on (System Settings, Privacy & Security),
add that line to the config, then run the pull once with
`launchctl kickstart -k gui/$(id -u)/com.skypane.backup-pull` and check the
log. Keep the Mac's backup folder out of unencrypted cloud sync and
external drives.

The companion's System view reads that marker and shows "last off-box
backup N ago", turning into a warning once the archive's own snapshot
timestamp is more than 3 days old, or if no pull has ever happened.

## History maintenance

`skypane-history-maintenance.service` is a hardened oneshot (no network,
write access to `/opt/skypane/state` only) that `skypane-history-maintenance.timer`
starts at 04:00 UTC each night, after the 03:15 UTC backup. It runs
`server/history_maintenance.py` from the current release and bounds every
frame's battery history, one file at a time:

- rolls raw `device_health` rows older than 90 days into one hourly row per
  UTC hour, and deletes only rows it has rolled up (a reading is counted in
  its hour or still raw, never lost, never twice);
- clears diagnostic data older than 90 days: it empties the diagnostic columns
  of old `device_health` rows and deletes old `device_events` rows, and never
  deletes a battery reading. This runs after each file's roll-up. The pages already hide diagnostic data older than 90 days, so
  until the timer is enabled the old data is hidden but not yet deleted;
- converts each populated history file once to incremental auto-vacuum (a
  one-time `VACUUM`, only when the disk has at least 2.5 times the file's
  size free; otherwise it prints `converted=skipped-space` and tries again
  another night);
- hands the freed pages back to the disk and truncates the write-ahead log.

Every frame's file is bounded from the first night, the same way.

`activate.sh` installs both unit files and smoke-tests the script on every
deploy, but it never enables or starts the timer: the owner does that once,
after a dry run. A deploy only restarts the timer when it is already running,
so a changed unit takes effect.

First-time order, on the VPS:

1. Take a backup and keep its name (see "Backups").
2. Dry run, which changes no file:

   ```bash
   sudo -u skypane /bin/sh -c 'cd /opt/skypane/current && exec /opt/skypane/venv/bin/python3 -I server/history_maintenance.py --state-dir /opt/skypane/state --dry-run'
   ```

   Read the first line (the SQLite version and the free bytes: a file still
   to be converted needs 2.5 times its own size free), and one line per file with
   its `auto_vacuum`, `freelist`, `bytes`, `to_roll_hours` and
   `to_delete_rows`, then a second line per file,
   `<label> diagnostics would_clear_rows=<n> would_delete_events=<n>`, the
   diagnostic data older than 90 days that a real run would clear (an upper
   bound where the same night's roll-up deletes some of those rows first). The
   last line is `done files=<n> failed=0`.
3. Enable the timer once:
   `sudo systemctl enable --now skypane-history-maintenance.timer`
4. Next morning, `journalctl -u skypane-history-maintenance.service` shows
   one line per file (`<label> rolled=... hours=... left=... auto_vacuum=...
   converted=... freed_pages=... checkpoint=...`), then for each file
   `<label> diagnostics cleared_rows=<n> events_deleted=<n>`, and `done
   files=<n> failed=0`.

To run it by hand, use the command of step 3 without `--dry-run`. It stops
starting new files after `--max-seconds` (default 600) and names the files
left for the next run. Exit codes: 0 when every file ran, 1 when at least one
file failed (the others still ran; the line names the file and the error
class, never a reading), 2 when `--state-dir` is not a directory. To stop it,
`sudo systemctl disable --now skypane-history-maintenance.timer`; nothing is
undone, and the next run picks up where history stands.

The archives written before a wipe are described under "Pairing, retiring and
re-activating a frame". An administrator reads the rolled-up and raw history
as described under "Read-only battery-history export".

Rolling back to a release from before this job reinstalls that release's unit
files and leaves this unit installed. If the timer is enabled, it then fails
each night (the script is not found) until the next deploy; it is noisy and
harmless.

## Restore

**Rehearsal (do this once, on the Mac, into a scratch directory — never
against your live state):**

```bash
SCRATCH=$(mktemp -d)
tar -xzf ~/Library/Application\ Support/SkyPane/backups/<newest>.tar.gz -C "$SCRATCH"
python3 -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('PRAGMA integrity_check').fetchone())" "$SCRATCH/history.db"
# expect: ('ok',)
SKYPANE_AUTH0_DOMAIN=rehearsal.example.test SKYPANE_AUTH0_CLIENT_ID=rehearsal \
    SKYPANE_AUTH0_CLIENT_SECRET=rehearsal \
    SKYPANE_COMPANION_PUBLIC_URL=https://rehearsal.example.test \
    SKYPANE_COMPANION_INSECURE_COOKIES=1 \
    server/.venv/bin/python3 companion/app.py --port 8650 --state-dir "$SCRATCH"
# open http://127.0.0.1:8650 - Flights and Health should show production
# history, Display and Device should show production settings.
```

**Production restore** (documented here; only run this for real if the
VPS's own state is actually lost or corrupted):

1. `sudo systemctl stop skypane-poll.timer skypane-poll.service skypane-companion skypane-byos`
2. `sudo mv /opt/skypane/state /opt/skypane/state.broken-<date>`
3. `sudo install -d -o skypane -g skypane -m 2775 /opt/skypane/state`
4. `sudo tar -xzf <archive> -C /opt/skypane/state` (this restores
   `fleet.db` and `metrics.db` too; an archive from before `metrics.db` existed
   restores without it, and the store restarts empty: the first poll run
   carries each frame's older counters over from the frames' own databases)
5. `sudo chown -R skypane:skypane /opt/skypane/state`
6. Recreate `/opt/skypane/skypane.env` from the password manager if the
   box itself was lost, not just its state (root:root 0600, see above).
7. `sudo systemctl start skypane-byos skypane-companion skypane-poll.timer`,
   then confirm with the "Verifying the deployment" checks below (the
   same probes `activate.sh` runs on every deploy).

### Rehearsal log

| Date | Archive | Result |
|------|---------|--------|
| 2026-09-24 | skypane-state-20260924T200731Z.tar.gz | integrity_check ok; restored into a scratch dir on the Mac and served by a local companion: flight history, Health, Display/Device settings, uploaded illustrations and the gallery all present. No gap found. |

## Sign-in (Auth0)

The companion signs people in through Auth0 (authorization code flow with
PKCE) and keeps its own roles and sessions in `fleet.db`. Frame
authentication is unchanged: a frame still authenticates with its MAC and
per-device secret, and Auth0 is not involved in any device request.

### Auth0 tenant (owner, once)

In the owner's EU Auth0 tenant:

1. Create a **Regular Web Application** (authorization code flow).
2. **Allowed Callback URLs**: exactly `https://<companion host>/callback`.
3. **Allowed Logout URLs**: exactly `https://<companion host>/login`.
4. On the database connection, **disable sign-ups**, and enable no social
   connection. People are invited from SkyPane, never self-registered.

### E-mail codes on the getting-started pages (owner, once)

The wizard's email step confirms the address with a six-digit code that
Auth0 mails (Passwordless, code mode) before it offers the first-password
link. The companion uses the Regular Web Application's own client id and
secret for this; the Management application deletes the short-lived
passwordless user each check leaves behind (`delete:users`, below). In the
dashboard:

1. Authentication > Passwordless > **Email**: turn it on, keep
   **OTP Expiry** at 600 seconds and **OTP Length** at 6, and set the
   message template to send the code (`{{ code }}`), not a magic link.
2. On that Email connection's **Applications** tab, enable the SkyPane
   Regular Web Application. Leave the connection's sign-ups allowed: each
   check creates a passwordless user, which SkyPane deletes at once.
3. On the Regular Web Application, Advanced Settings > **Grant Types**:
   tick **Passwordless OTP** and save.

Without these the code page still shows, no code arrives, and every typed
code is refused; nothing else changes.

With the Email connection enabled on the Regular Web Application, Auth0 may
also offer an e-mail code on its login page. To keep the login page as it
is, create a separate Regular Web Application (for example "SkyPane codes",
no callback URL), enable the Email connection on it instead of on the
sign-in application, tick its **Passwordless OTP** grant, and set its
credentials in `/opt/skypane/skypane.env` as
`SKYPANE_AUTH0_CODE_CLIENT_ID` and `SKYPANE_AUTH0_CODE_CLIENT_SECRET`; the
companion then mails and checks the codes with that application.

### Environment variables

Set these in `/opt/skypane/skypane.env` (`root:root 0600`; the secret
lives nowhere else), then `sudo systemctl restart skypane-companion`:

- `SKYPANE_AUTH0_DOMAIN=<your-tenant>.eu.auth0.com`
- `SKYPANE_AUTH0_CLIENT_ID=<auth0-client-id>`
- `SKYPANE_AUTH0_CLIENT_SECRET=<auth0-client-secret>`

The three are required: the companion refuses to start with none or a
partial set, and Auth0 is the only way to sign in. The callback
and logout URLs are derived from `SKYPANE_COMPANION_HOST` (or the optional
`SKYPANE_COMPANION_PUBLIC_URL`); nothing is ever read from the request
Host header.

### Auth0 invitations (machine-to-machine)

Optional. When configured, inviting someone from the companion also creates
their Auth0 database user and shows a one-time link to set a password; the
link is shown once and is never stored or logged. The first link of a person
lasts 5 days; a link created again ("Send a new invitation") lasts 24 hours.
Without it the invitation
stays local and you create the Auth0 user by hand. These steps are the
owner's, in the Auth0 dashboard:

1. Create a **Machine to Machine** application (a separate one from the
   Regular Web Application above).
2. Authorise it for the **Auth0 Management API** with exactly five
   permissions, `create:users`, `create:user_tickets`, `delete:users`,
   `update:users` and `read:users`, and no other. `read:users` finds the
   Auth0 user an invitation created when the account is deleted before it
   ever signed in (SkyPane learns the Auth0 id only at the first sign-in);
   without it that deletion leaves the Auth0 user behind and the audit row
   says `permission_denied`. `update:users` lets a
   person change their e-mail address from Account, and copies the first
   and last name they save onto their Auth0 profile (a refused copy is
   audited as `user.names_sync` and keeps the local name); without it the change
   fails with "Your address could not be changed" and the audit row says
   `permission_denied`. `create:user_tickets` also serves the Account
   password change. `delete:users` lets a
   deleted SkyPane account take its Auth0 user with it (Applications > APIs
   > Auth0 Management API > Machine to Machine Applications, open the
   application's permissions, tick `delete:users`, Update). Without it the
   SkyPane account is still deleted, the audit row says
   `permission_denied`, and you delete the Auth0 user by hand (User
   Management > Users).
3. Note the name of the database connection the people are created on
   (Authentication > Database) and its connection id (`con_` followed by 16
   letters or digits, on the same connection's settings page). The id is
   required to send a new invitation to someone who already has an Auth0
   account: without it (or with a malformed one) that action fails closed
   with a message to the administrator and the audit row says
   `user_exists_connection_id_missing` or `connection_id_invalid`. It is not
   a secret, but a real value never goes in this repository.
4. In `/opt/skypane/skypane.env` (`root:root 0600`, the same file and mode
   as the other Auth0 secret) add:

   - `SKYPANE_AUTH0_MGMT_CLIENT_ID=<auth0-mgmt-client-id>`
   - `SKYPANE_AUTH0_MGMT_CLIENT_SECRET=<auth0-mgmt-client-secret>`
   - `SKYPANE_AUTH0_DB_CONNECTION=<auth0-database-connection-name>`
   - `SKYPANE_AUTH0_DB_CONNECTION_ID=<auth0-database-connection-id>`
   - `SKYPANE_AUTH0_CUSTOM_DOMAIN=<auth0-custom-domain>` (only if the tenant
     uses a custom domain: the invitation link is shown only when it is an
     https address on the tenant domain or this one)

   then `sudo systemctl restart skypane-companion`. The values reach the
   service only through the environment file; no unit file carries them.

Rotate: rotate the client secret on the application in the dashboard, edit
the line in the environment file, restart the companion. Revoke: delete the
machine-to-machine application (or remove its Management API
authorisation); the companion then reports invitations as not configured
and keeps working. Sign-ups stay disabled, and an Auth0 account alone
grants nothing: signing in still requires the local invitation.

### Inviting and managing people

```bash
FLEET="sudo -u skypane /opt/skypane/venv/bin/python3 /opt/skypane/current/stub-server/fleet_cli.py --state-dir /opt/skypane/state"
ssh <ssh-target> "$FLEET users add --email someone@example.org --role user"
ssh <ssh-target> "$FLEET users unlink-identity --email someone@example.org"
ssh <ssh-target> "$FLEET users disable --email someone@example.org"
```

The person signs in with the same verified email. `unlink-identity` lets
someone who lost their Auth0 account sign in with a new one; `disable`
ends their sessions. Always run the CLI as the `skypane` user: run as
root it leaves a root-owned `fleet.db` or `-wal` file the companion
cannot write, and sign-in then fails closed with a 503.

### Real-tenant smoke test (manual, owner)

1. Sign in through Auth0 and confirm the session and the Account page.
2. Send a token request with a wrong `code_verifier` and confirm Auth0
   rejects it.
3. Sign out and confirm the browser returns to the allowed logout URL,
   and that signing in again prompts for credentials (the Auth0 session
   ended). The logout URL uses `/v2/logout`; on newer tenants verify its
   behaviour here. The URL builder is isolated so it can switch to the
   tenant's `end_session_endpoint`.

### Log redaction

Caddy drops the `code`, `state` and `error_description` query keys from
the companion access log. `caddy validate` runs in `activate.sh`; also
check that a real `/callback` line in `journalctl -u caddy` shows no
query values.

### Schema v2 and rollback

(Historical, see "Schema v5 and rollback".)

`fleet_migrate` upgrades `fleet.db` from schema 1 to 2 before the symlink
swap, as the `skypane` user, after the backup. The previous release's byos
refuses a v2 file as too new and serves from the legacy files, so a
rollback keeps the frame working, but Health shows a fleet fault until the
new release is live again. Backups now contain the `sessions` table
(hashes only); restoring one brings back unexpired sessions.

### Schema v3 and rollback

(Historical: this describes the release that introduced schema 3. Schema 5
ends the rollback path described here; see "Schema v5 and rollback".)

The pairing and console release adds schema 3 (pending frames, the audit
log, a location owner column). The `activate.sh` dry-run prints
`upgrade fleet.db schema 2 -> 3`; the migration runs after the backup and
before the symlink swap, and is expand-only. The previous release's byos
refuses a schema 3 file as too new and falls back to the legacy files;
Health shows a fleet fault until the new release is live again. Frames
claimed after the upgrade have no legacy token, so after a rollback they
fail with 401 and then 403 and back off for up to 6 hours. Frames that
existed before the upgrade keep working from the legacy files. Restoring a
backup taken at schema 3 needs this release or later.

### Schema v4 and rollback

The device co-management release adds schema 4: one table
(`device_co_managers`), one index and two triggers that keep a frame owner
from also being a co-manager of the same frame. No existing table or row
changes, so no frame's registry entry, files or image are touched.
The `activate.sh` dry-run prints `upgrade fleet.db schema 3 -> 4`; the
migration runs after the backup and before the symlink swap, and is
expand-only. The previous release at the time (schema 3) refused a schema 4 `fleet.db`
as too new (`FleetDbTooNew`) and fell back to the legacy files, exactly as
it did for schemas 2 and 3 (historical: the legacy files are retired, and
schema 5 ends this rollback path); Health shows a fleet fault until the new
release is live again. While rolled back, co-managers cannot reach the
companion fleet store, and the frame itself keeps polling from the legacy
files. Rolling forward again needs no manual step, because the table and its
rows survive. Restoring a backup taken at schema 4 needs this release or
later.

### Schema v5 and rollback

The retirement release adds schema 5: the `sessions` table is rebuilt so
that `principal` can only be `user` and `user_id` is `NOT NULL`, and any
`legacy-admin` row (an expired session of the removed shared-password
sign-in) is deleted; the deploy log prints `fleet.db schema 5: removed N
legacy-admin session row(s)` when there was one. User sessions, their
columns and both indexes are kept. The step runs in one transaction after
the backup, after the Caddy validation and the staging of the units, and
before the symlink swap, and verifies the row counts and the
foreign keys before it commits; a failure rolls back and leaves a schema 4
file. The `activate.sh` dry-run prints `upgrade fleet.db schema 4 -> 5`, and
`python3 -m server.sqlite_migrations report` on a schema 4 file lists
`step=5:sessions-user-principal-only` with the row count.

Unlike schemas 3 and 4 this is **not rollback-safe**: the previous release
(schema 4 code) refuses a schema 5 file as too new (`FleetDbTooNew`), and
the legacy identity files it would fall back to are retired. The recovery
is the nightly backup: restore the last archive taken before the deploy
(a schema 4 file) with the previous release, accepting the loss of what was
written since. A backup taken at schema 5 needs this release or later.

An automatic rollback after this step leaves that previous release live
but locked out of `fleet.db`. The deploy log then says so on stderr
(`fleet.db is newer than releases/<sha>`), and the same condition shows in
Health as a fleet fault. Restore as described above.

### Schema v6 and rollback

The getting-started release migrates `fleet.db` to schema 6: three nullable
columns, `pending_devices.claim_sha256` (the SHA-256 of a console-prepared
frame's claim token, see "Preparing a frame from the console") and
`users.first_name` and `users.last_name` (filled in by the person or the
wizard). No existing row is touched. The `activate.sh` dry-run prints
`upgrade fleet.db schema 5 -> 6`, and `python3 -m server.sqlite_migrations
report` on a schema 5 file lists `step=6:claim-token-and-names`.

Like every step since 5, this is **not rollback-safe**: the previous release
(schema 5 code) refuses a schema 6 file as newer than supported
(`FleetDbTooNew`). The way back is the backup the deploy takes just before
the migration: restore that archive (a schema 5 file) with the previous
release, accepting the loss of what was written since, frames claimed
through the wizard included.

### Schema v7 and rollback

The account deletion release migrates `fleet.db` to schema 7: the
`audit_log_no_update` trigger is replaced. The audit log stays append-only,
except that deleting a person's account may replace their address in the
rows that name them with the redaction label (`deleted user #<id>`) and clear
the source address; no other column may change and no row may be deleted.
No row is touched by the step itself. The `activate.sh` dry-run prints
`upgrade fleet.db schema 6 -> 7`, and `python3 -m server.sqlite_migrations
report` on a schema 6 file lists `step=7:audit-redaction-of-deleted-users`.

This step is **not rollback-safe** either: the previous release (schema 6
code) refuses a schema 7 file as newer than supported (`FleetDbTooNew`).
The way back is the backup the deploy takes just before the migration:
restore that archive (a schema 6 file) with the previous release, accepting
the loss of what was written since.

### Schema v8 and rollback

The tester feedback release migrates `fleet.db` to schema 8: two new tables
(`feedback` for the messages testers send, `feedback_prompts` for the
invitations they dismissed or answered) and two indexes. No existing table
or row is touched. The `activate.sh` dry-run prints `upgrade fleet.db schema
7 -> 8`, and `python3 -m server.sqlite_migrations report` on a schema 7 file
lists `step=8:feedback-and-prompts`.

This step is **not rollback-safe** either: the previous release (schema 7
code) refuses a schema 8 file as newer than supported (`FleetDbTooNew`), so
`activate.sh`'s automatic swap-back cannot bring the old release back on
this state. The way back is the backup the deploy takes just before the
migration: restore that archive (a schema 7 file) with the previous release,
accepting the loss of any feedback sent since.

## AI-suggested airline names

In the Airlines editor (`/airlines/manage`, administrators only) each
unidentified callsign prefix can carry a name proposed by a small Claude
model (`claude-haiku-5-5`). The proposal is shown as a "Suggestion" with a
round check; nothing is applied until a person presses the check or types a
name, and the check posts to the same route as manual naming. A suggestion
only fills a gap: "Name it" stays when there is none, when the service is off
or when it fails.

- **Off by default.** The feature exists only while `SKYPANE_ANTHROPIC_API_KEY`
  is set in `/opt/skypane/skypane.env` (`root:root 0600`). Without it the
  editor is exactly the manual flow and no network call is made. To switch it
  off or revoke it, delete the line (and revoke the key in the Anthropic
  console), then `sudo systemctl restart skypane-companion`.
  `SKYPANE_ANTHROPIC_BASE_URL` is a loopback-only test seam; never set it in
  production (a non-loopback host is ignored).
- **What leaves the server.** The three-letter prefix and up to four sample
  callsigns of that prefix, nothing else: no frame, owner, user, location or
  device data. The call is made from the companion's administrator route (one
  request at a time, after the page has rendered), never from the poll timer.
- **Cache.** `airline_suggestions.json` in the state root (`SKYPANE_STATE_DIR`):
  one entry per prefix with the proposed name, the model id and the date. A
  prefix is asked once ever; "no idea", a removed suggestion and a named
  prefix are kept as decisions and never asked again. A failed request is
  retried after 15 minutes (6 hours for an authentication, billing or request
  error). To ask again for one prefix, delete its entry from the file (the
  file is read on each request, no restart needed).
- **Caps.** At most 10 calls per rolling hour and 60 per rolling day across all
  prefixes; over the cap the editor simply shows "Name it". One attempt per
  call, 3.05 s connect and 8 s read timeout.
- **Logs.** A failed call writes one line to the companion's journal:
  `airline_suggest: prefix=OCN reason=http_529 request_id=req_...`. The key,
  the request and the response body are never logged; `request_id` is the
  Anthropic request id for support.

## Read-only battery-history export

The companion can serve the `device_health` table (battery history) as
JSON Lines over HTTPS, so an automated reader can fetch it without SSH.
It is off by default. The route is `GET /api/export/battery-history?since=<UTC time>`,
for example `since=2026-10-23T04:25:00Z`. Each line is one JSON object with
eighteen keys: `ts`, `battery_mv`, `fw_version`, `boot_reason` and `rssi`,
followed by the thirteen wake keys `wake_seq`, `boot_ms`, `wifi_ms`,
`wifi_attempts`, `prev_seq`, `prev_awake_ms`, `prev_request_ms`,
`prev_download_ms`, `prev_draw_ms`, `prev_spi_ms`, `prev_tls_ms`,
`prev_redraw` and `prev_outcome`. All eighteen are always present; the wake
keys are null for a frame that did not send the telemetry header and for
rows from before it existed. The SSH export in
`hardware/FIELD-VALIDATION-FR.md` keeps its five columns. The new columns
are added by the poll oneshot after a deploy; until it has run, the export
returns the five old values with the new keys null. Nothing else is
exposed, and nothing is ever written.

Access is by bearer token only (`Authorization: Bearer <token>`). A session
cookie never grants access. `since` must be a UTC time in that exact format,
at most 400 days old and at most a day ahead; any other query parameter is
refused with 400. More than 100000 matching rows answers 413. Ten failed
attempts in a minute from one client address answer 429 for that client.

To read another frame's battery history (each frame keeps its own
`history.db` under `devices/<id>/`), add one optional parameter to this
route only: `GET /api/export/battery-history?since=<UTC time>&device=<device id>`,
for example `device=d_1a2b3c4d`. Without `device` the answer is the primary
frame's, exactly as before. With it, the rows, columns, `since` rules, 413
cap and line format are the same, read from that frame's own `history.db`
(read-only; nothing is created or written). The id must be a registered
frame in `fleet.db`; a retired frame whose data is still kept stays readable.
Errors: 400 for an id that is not `d_` plus eight lowercase hex digits
(empty, too long, `..`, slashes and encoded forms included), for a missing
`since`, a repeated `device` or any other parameter; 404 for a well-formed id
that is not registered (the body names no id, and no route lists ids); 503
when that frame has no readable `history.db` yet. The same bearer token, a
session cookie that never grants access, and the same failed-attempt
throttle apply. `flights`, `poll-cycles` and `status` still refuse `device`
with 400.

**Administrator read-out.** Signed in as an administrator (no token), the
companion also serves `GET /fleet/export/battery-history`. A frame's Battery
page links to it for that frame; the whole fleet and one hardware type are read
by writing the address in the browser, with no `frame` or with `type=`. Optional
parameters, each at most once: `frame=<device id>` or `type=<hardware type key>` (not both), and
`since=` and `until=` as UTC times written `YYYY-MM-DDTHH:MM:SSZ` (`since`
inclusive, `until` exclusive). The answer is NDJSON with no row cap: `hourly`
lines (rolled-up hours) and `raw` lines per frame, an `error` line for a
frame that could not be read (the others still follow), and a final `end`
line with the row, frame and error counts. Every frame is read the same way,
from its first reading unless `since` is given; a data line carries no
`clean` flag. Each accepted read writes one Activity row naming its scope (the frame, the type
or the fleet, and the bounds), never a reading. The bearer-token route above
keeps serving raw rows only, so after the first nightly run it covers the
last 90 days.

### Debugging exports

The same token also opens three more read-only routes under `/api/export/`,
so a missed flight or an odd screen can be explained without SSH. They share
the token, the throttle and the 400/401/413/429/503 answers above, and the
cloud-environment secret (path prefix `/api/export/`) already covers them.

| Route | Answers |
|-------|---------|
| `GET /api/export/flights?since=<UTC time>` | JSON Lines of `runway_events`: `ts`, `hex`, `callsign`, `aircraft_type`, `confirmed_state`, `corroborated`, `route_source`, `airline`, `origin`, `destination`, `tracked_runway`, `gallery_name`. Only flights that reached the display have a row. |
| `GET /api/export/poll-cycles?since=<UTC time>` | JSON Lines of the `poll_cycles` trace: one row for each cycle that saw, queued, dropped or drew an aircraft (`detected_*`, `shown_*`, `confirmed_state`, `render_state`, `state_source`, `pending`, `pending_hexes`, `dropped`, `redraw_blocked`, `panel_changed`, `source_fault`, `tracked_runway`; booleans as 0 or 1). Kept for 14 days. |
| `GET /api/export/status` | One JSON object, no parameter: the flight on the panel and its state, the display queue with each entry's age, the previous flight, `last_advance_at`, `last_flight_redraw_at`, a few settings (`wake_interval_s`, `tracked_runway`, `display_enabled`, quiet hours, `timezone`), the check-interval experiment (`null` when inactive) and the pipeline heartbeat. |

None of them exposes a location, a name, a path or a secret: `status` copies
a fixed list of fields, never whole files. `poll_cycles` appears after the
first poll cycle that runs the new release; until then `poll-cycles` answers
with no lines.

### Enable

1. On your own machine, generate a token (never on a shared screen, never
   in chat):

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

2. On the VPS, add one line to `/opt/skypane/skypane.env` (root-only,
   never committed):

   ```
   SKYPANE_EXPORT_TOKEN=<the token>
   ```

3. Restart the companion: `sudo systemctl restart skypane-companion`.
4. In the claude.ai cloud environment settings, add a network secret: type
   `Bearer`, allowed site = the companion hostname (`SKYPANE_COMPANION_HOST`),
   path prefix `/api/export/`, header `Authorization` with prefix `Bearer`,
   and the token as the value. The platform adds the header to requests to
   that host and path; the reader never sees the token.

The token must be the generated value, exactly as printed: no quotes, no
spaces, nothing else on the line. A stray space or quote means it never
matches and the route answers 401, then 429 after ten tries, which can look
like an attack. Do not choose a token by hand; a short or patterned one
defeats the throttle. If the reader shares an outbound address with other
users, someone else's failed attempts can make the throttle answer 429 to
the reader for up to a minute; the block clears by itself.

### Rotate or revoke

To rotate, repeat steps 1 to 3 with a new token and update the network
secret. To revoke, delete the `SKYPANE_EXPORT_TOKEN` line and restart
`skypane-companion`: the route then answers 404, exactly like an unknown
path. A value shorter than 32 characters also leaves it off.

### Logging

Caddy's access log redacts the `Authorization` header (see the comments in
`deploy/Caddyfile`), and the companion never logs a header. The `since`
query string is logged by Caddy; it is a time, not a secret. No Caddyfile
change is needed for this route.

## Owner command endpoint

`skypane-ops.service` runs `deploy/ops/skypane_ops.py` on `127.0.0.1:8644`.
Caddy forwards `/api/ops/*` on the companion hostname to it. It exists for an
operator whose only way out is an HTTPS proxy, such as a Claude cloud
session: SSH cannot leave that environment, but HTTPS can.

| Route | What it does |
|-------|--------------|
| `GET /api/ops/health` | `{"ok": true}` when the token matches |
| `POST /api/ops/exec` | Runs `{"command": "...", "timeout_s": 120, "stdin": ""}` with `bash -c` and answers `exit_code`, `stdout`, `stderr`, `timed_out`, `duration_s`, `stdout_truncated`, `stderr_truncated` |

The command runs as `ubuntu` with its passwordless sudo, exactly like an SSH
login, so **the token is as powerful as the owner's SSH key**. The unit is
deliberately unsandboxed for that reason, and CI's offline exposure score
skips it by name. Timeouts go up to 900 s, and each output is capped at
2 MiB. At most four commands run at once, and a timeout kills the whole
process group. Ten failed attempts in a minute block a client for the rest
of that minute. Each run writes one JSON line to the journal (client, exit
code, duration, the command's length and the first 16 hex characters of its
SHA-256), never the command text or its output: `journalctl -u skypane-ops`.

### Operating rules

The endpoint sits outside the reviewer-gated deploy path, behind one bearer
token. The owner keeps it running so that Claude sessions can operate the
VPS; the residual risk is a stolen token, so:

- Rotate the token (see "Rotate or revoke" below) whenever it may have
  leaked, and at least when a person who held it no longer should.
- To close the path entirely between operator sessions, disable it
  (`sudo systemctl disable --now skypane-ops`) and enable it again when needed.
- Never put a secret in command text or stdin: the command reaches the VPS
  shell and the operator's own transcript. Read secrets on the VPS from
  their files instead (`sudo cat` piped into the command that needs them).

### Turn it on (once, over SSH)

Every deploy installs the unit. It stays inert (`ConditionPathExists`) until
the token file exists:

```bash
sudo install -d -m 0700 /etc/skypane
python3 -c "import secrets; print(secrets.token_urlsafe(48))" | sudo tee /etc/skypane/ops-token >/dev/null
sudo chmod 0600 /etc/skypane/ops-token
sudo systemctl enable --now skypane-ops
sudo cat /etc/skypane/ops-token
```

Then, in the claude.ai cloud environment settings, add a network secret:
type `Bearer`, allowed site = the companion hostname, path prefix
`/api/ops/`, header `Authorization` with prefix `Bearer`, and the token as
the value. The session never sees the token. From the session,
`python3 scripts/vps_exec.py --health` checks it, and
`python3 scripts/vps_exec.py -- 'systemctl status caddy'` runs a command.

A deploy only `try-restart`s the unit (after the swap and after a
rollback), which loads the new release's script. To restart it from a
command it is running, detach the restart:
`sudo systemd-run --on-active=3 systemctl restart skypane-ops`.

### Rotate or revoke

To rotate, write a new token into `/etc/skypane/ops-token` (the same
`token_urlsafe(48)` command as above, over SSH), run
`sudo systemctl restart skypane-ops` and update the network secret. To
revoke, run `sudo systemctl disable --now skypane-ops` and delete the file.
Caddy then answers 502 on `/api/ops/`.

## Verifying the deployment

```bash
# From outside the VPS (your laptop): TLS + auth gate.
# 401 is the correct, expected result without a bearer token - it proves
# both a valid TLS handshake happened and the auth gate is active.
curl -sI https://<public-host>/device/v1/display

# The app port must NOT be reachable directly (ufw denies it):
curl -sI --connect-timeout 3 http://<vps-ip>:8642/device/v1/display   # expect: refused or timeout
# (byos listens on 127.0.0.1 only and ufw denies the port.)

# On the VPS: timer is active and cycling.
ssh ubuntu@<vps-ip> systemctl is-active skypane-poll.timer
ssh ubuntu@<vps-ip> journalctl -u skypane-poll -n 20

# On the VPS: Caddy is terminating TLS and proxying correctly.
ssh ubuntu@<vps-ip> journalctl -u caddy -n 20

# The companion interface answers over TLS on its own hostname, and an
# unauthenticated request redirects to the login page rather than serving
# content (302/303 to /login, not 200):
curl -sI https://<companion-host>/ | head -1

# The companion port must NOT be reachable directly either (ufw denies it,
# same as the app port above):
curl -sI --connect-timeout 3 http://<vps-ip>:8643/   # expect: refused or timeout
```

### Battery history source

A frame's `device_health` rows are written by the device server
(`stub-server/byos_server.py`) while it answers `/device/v1/display`, into
the history database of the frame that sent the request, in its own
`devices/<id>/` directory. Nothing reads Caddy's
access log for battery telemetry: the log is kept as an operational record
only, and the poll timer no longer takes a `--caddy-log` argument.

The device site block's access log still records each request's connecting
address, but its format filter (`deploy/Caddyfile`) deletes the `X-Diag` and
`X-Wake-Stats` request headers, so the health headers of a frame do not reach
the log. The filter is part of the rendered site file, so it takes effect with
the deploy of the release that contains it, and `caddy validate` in
`activate.sh` checks it.

## Reading logs

```bash
ssh ubuntu@<vps-ip> journalctl -u skypane-poll -f       # follow the poll cycle live
ssh ubuntu@<vps-ip> journalctl -u skypane-byos -f       # follow device requests live
ssh ubuntu@<vps-ip> journalctl -u skypane-companion -f  # follow companion interface activity live
ssh ubuntu@<vps-ip> journalctl -u caddy -f               # follow TLS/proxy activity live

# Which ICAO prefixes has the panel failed to name recently, and how often
# (within journald's retention window)?
ssh ubuntu@<vps-ip> journalctl -u skypane-poll | grep -o 'unknown_prefix=[A-Z]\{3\}' | sort | uniq -c | sort -rn

# The same question, answered from the durable record instead - survives
# past journald's retention window. Streams
# poll_state.json off the VPS and reads its unresolved_prefixes key,
# sorted by count (most-recurring first); count is per poll cycle, not per
# distinct flight. Uses python3, not jq - the VPS is provisioned with a
# Python interpreter because it runs the poll loop, and jq is not in
# provision.sh's install list.
ssh ubuntu@<vps-ip> cat /opt/skypane/state/poll_state.json | python3 -c "import json, sys; reg = json.load(sys.stdin).get('unresolved_prefixes', {}); [print(prefix, e.get('count'), e.get('first_seen'), e.get('last_seen'), e.get('example_callsign')) for prefix, e in sorted(reg.items(), key=lambda kv: -kv[1].get('count', 0))]"
```

A prefix appearing repeatedly is a carrier serving this airport the panel
cannot yet name; the fix is to confirm it against a real callsign via
adsbdb and add a row to the airline-prefix table in `server/plane/airline_prefixes.py`,
following that table's existing sourcing discipline. Remember the count is
poll cycles, not distinct flights — an aircraft held on the runway across
several cycles inflates the number for that one arrival.

## byos listens on loopback only

`skypane-byos.service` starts `stub-server/byos_server.py` with
`--bind 127.0.0.1` (the flag defaults to `0.0.0.0` for the LAN stub flow)
and carries `IPAddressDeny=any` + `IPAddressAllow=localhost`: byos makes
no outbound connections and Caddy on loopback is its only client.
`ufw deny 8642/tcp` (plus ufw's own default-deny-incoming policy) stays
as a second layer. byos takes no secret on its command line or in its
environment — enrolment uses the per-device secret hashes in `fleet.db`
(see "Device enrolment (per-device secret)" above). To check on the VPS:

```bash
sudo ss -ltnp | grep -E ':8642 '   # expect 127.0.0.1:8642 only
pgrep -af byos_server.py           # expect --bind 127.0.0.1 and no --secret
```

## Rolling back

If a frame is being calibrated, read "Per-frame screen calibration" first: finish the
calibration screen before rolling back.

See "Ship the code" above: `activate.sh` already rolls a *failing* deploy
back to the previous release automatically, and prints the manual command
for deliberately reverting to an older, already-working release (a
release built for an older `fleet.db` schema than 8 cannot run on today's
state; see the "Schema vN and rollback" sections; what a server rollback does to the release policy is
under "Recommended release, pause and breaker"). Code and
configuration are reproducible from this repository at any commit — but
`/opt/skypane/state` (flight history, device tokens, settings, uploaded
illustrations, `gallery/`) is not, which is exactly why it is backed up
nightly and pulled off-box (see "Backups" and "Restore" above).

## Private repository (GitHub Free plan)

Once the repository is private it sits on a personal account with no
collaborators, on the GitHub Free plan. The Free plan does not provide
branch protection, rulesets, deployment environments, secret scanning or
push protection for private repositories, and nothing in this setup relies
on any of them.

Where each control lives instead:

| Concern | Where it lives now |
|---------|--------------------|
| Production deploy | Manual `deploy.yml` (see "Production deploy (started by hand)"): main only, `confirm_sha`, a green CI run for the commit. It uses a dedicated deploy key, and the owner has decided to rely on that key alone, with no server-side restriction of it. |
| Firmware signing | The owner's Mac, with `scripts/fw_publish_signed.py` (see `firmware/SIGNING.md`). GitHub holds no signing key; CI only builds unsigned images. |
| CI | The self-hosted runner kit in `deploy/runner/README.md`, selected by the repository variable `CI_RUNS_ON`. The kit exists, but the runner is still to be installed and `CI_RUNS_ON` is still unset, so CI runs on GitHub-hosted runners until the owner completes the install steps in that file. |
| Secret handling | The deploy secrets live in the `production` environment once the owner-side steps in "Production deploy (started by hand)" are done; the signing secret was deleted from GitHub. |

Three consequences to remember:

- Repository-level secrets are readable by a workflow on any branch of the
  repository. Keep the deploy secrets in the `production` environment only,
  with a required reviewer, so write access alone does not release them.
- Branches pushed by assistant sessions run their code on the Mac runner
  once it is live, inside its isolated VM.
- Environment settings cannot be edited once the repository is private, so
  any change to an environment or its secrets has to be made before the
  visibility changes.

Dependabot is hosted and free. Its pull requests run CI on the runner
selected by `CI_RUNS_ON`; its "run on self-hosted runners" setting stays
off.

Hosted fallback: delete the repository variable (`gh variable delete
CI_RUNS_ON`) and every job runs on GitHub-hosted `ubuntu-latest` again. A
private repository gets the smaller 2-vCPU runner and a monthly allowance
of free minutes, so a full CI run is slower than on a public repository and
can use up the allowance.

Job layout: 8 test jobs (6 browser shards, 2 non-browser shards) plus
`static` and the aggregate `test` job. Two single-job runners run 4 test
jobs each; a four-runner host runs 2 each. On hosted runners every extra
shard costs one more job set-up (1 to 4 minutes billable). The wall-clock
gain on the Mac has not been measured yet.

Watched risk: GitHub announced, then postponed with no date, a per-minute
charge for self-hosted runners. Re-check the GitHub Actions changelog
before relying on the free runner.

### Checking after a change

After changing visibility, the runner or the tokens, check in this order:

1. A session can clone, push a branch, open a draft pull request through
   the REST API and read the CI status and job logs (its token is valid).
2. A pull request run goes green on the selected runner, and the hosted
   fallback works once.
3. Dependabot: "Check for updates" opens a pull request and its CI runs.
4. The nightly backup pull still succeeds (it uses SSH to the VPS, not
   GitHub).
5. A `deploy.yml` run from main downloads the firmware releases with
   `gh release download` and the import reports each tag as existing.
6. A firmware release dry run with `scripts/fw_publish_signed.py --dry-run`
   verifies and publishes nothing.

## Secrets discipline

No cloud-provider API token is used in this flow (the OVH VPS is created
by hand in the console — see the one-time human steps above). Each
frame's enrolment secret lives only in that frame's own flash; this VPS
stores only its SHA-256 hash, in `fleet.db` under
`${SKYPANE_STATE_DIR}`. `skypane.env.example` carries placeholders only
for what remains a real secret there (the Auth0 client secret); the
real `skypane.env` is root:root 0600, gitignored (`deploy/.gitignore`),
and lives solely on the VPS. The `skypane-backup`
pull key is restricted by its forced command to `list`/`get`/`ack` over
the archives directory only — it can never read `skypane.env` or open a
shell (see "Backups" above). Before any commit touching this directory,
confirm `git status --porcelain` shows no real env file, private key, or
token staged, and that `git log -p` for the commit contains no secret
value.
