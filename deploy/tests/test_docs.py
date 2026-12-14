# SPDX-License-Identifier: AGPL-3.0-only
"""deploy/tests/test_docs.py -- deploy/README.md corrections: the "fully
reproducible" claim is gone, backups/restore are documented, the
release-layout deploy flow replaces the old rsync description, env
ownership matches provision.sh, and every operator example logs in as
`ubuntu@`, never `root@`.
"""
import re
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_README = _REPO_ROOT / "deploy" / "README.md"


def _text():
    return _README.read_text()


def test_no_fully_reproducible_claim():
    assert "fully reproducible" not in _text().lower()


def test_no_root_at_login_examples():
    assert "root@" not in _text()


def test_has_restore_section_and_rehearsal_log():
    text = _text()
    assert any(
        line.startswith("## ") and "Restore" in line for line in text.splitlines()
    )
    assert "Rehearsal log" in text


def test_documents_ssh_hardening_dropin():
    text = _text()
    assert "00-skypane.conf" in text
    assert "PermitRootLogin no" in text


def test_documents_offbox_marker():
    assert "SKYPANE_OFFBOX_MARKER" in _text()


def test_documents_release_layout_and_activate_sh():
    text = _text()
    assert "releases/" in text
    assert "activate.sh" in text


def test_documents_gallery_in_backups():
    assert "gallery" in _text()


def test_env_file_no_longer_documented_as_skypane_owned():
    assert "chown skypane:skypane /opt/skypane/skypane.env" not in _text()
    assert "root:root" in _text()


def test_readme_syntax_present_for_every_deploy_script_referenced():
    # Cheap drift guard: every script file this README names in a code
    # fence must actually exist under deploy/.
    text = _text()
    for name in (
        "provision.sh",
        "harden_sshd.sh",
        "deploy.sh",
        "activate.sh",
        "render_caddyfile.sh",
        "install-backup-key.sh",
        "install-launchagent.sh",
        "skypane-backup-pull.sh",
        "skypane_backup.py",
        "backup_gate.py",
    ):
        assert name in text, f"{name} is no longer mentioned in deploy/README.md"


def test_documents_shared_host_caddyfile_layout_and_migration():
    text = _text()
    assert "/etc/caddy/sites/skypane.caddy" in text
    assert "import sites/*.caddy" in text
    assert "sudo cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.pre37" in text
    # The revert path copies the backup back and reloads.
    assert "sudo cp /etc/caddy/Caddyfile.pre37 /etc/caddy/Caddyfile" in text
    assert "cortege.algernon.is" in text


def _firmware_section():
    text = _text()
    start = text.index("## Firmware releases (OTA)")
    end = text.index("\n## ", start + 1)
    return text[start:end]


def test_firmware_cli_runs_from_the_release_dir_as_the_skypane_user():
    """`ubuntu` cannot cd into /opt/skypane/current, so every firmware_cli command example
    (inside a code fence) must run its cd inside the sudo -u skypane shell, before the exec
    of the module"""
    section = _firmware_section()
    fenced_blocks = section.split("```")[1::2]
    command_lines = [
        line for block in fenced_blocks for line in block.splitlines()
        if "server.firmware.cli" in line]
    assert command_lines, "expected at least one firmware_cli command example"
    for line in command_lines:
        assert "sudo -u skypane /bin/sh -c 'cd /opt/skypane/current && exec " in line, line
        assert line.index("cd /opt/skypane/current") < line.index("-m server.firmware.cli"), line


def test_firmware_section_names_both_hosts_with_placeholders_only():
    section = _firmware_section()
    assert "<public-host>" in section
    assert "<companion-host>" in section
    assert ".ovh" not in section


def _auth0_section():
    text = _text()
    start = text.index("## Sign-in (Auth0)")
    return text[start:text.index("## Verifying the deployment", start)]


def test_documents_auth0_sign_in():
    section = _auth0_section()
    for name in (
        "SKYPANE_AUTH0_DOMAIN",
        "SKYPANE_AUTH0_CLIENT_ID",
        "SKYPANE_AUTH0_CLIENT_SECRET",
        "https://<companion host>/callback",
        "https://<companion host>/login",
        "unlink-identity",
        "wrong `code_verifier`",
        "refuses a v2 file as too new",
        "sessions",
    ):
        assert name in section, name


def test_auth0_section_has_placeholders_only():
    section = _auth0_section()
    assert "<auth0-client-secret>" in section
    assert ".auth0.com" not in section.replace("<your-tenant>.eu.auth0.com", "")


def test_retired_password_variables_appear_only_in_the_upgrade_note():
    text = _text()
    start = text.index("**Upgrade note:**")
    end = text.index("\n\n", start)
    rest = text[:start] + text[end:]
    assert "Upgrade note" in text[start:end]
    for name in ("SKYPANE_COMPANION_PASSWORD", "SKYPANE_LEGACY_PASSWORD_LOGIN"):
        assert name in text[start:end]
        assert name not in rest


def _typed_release_section():
    text = _text()
    start = text.index("### Per-hardware-type releases")
    return text[start:text.index("## Backups", start)]


def test_deploy_readme_documents_typed_release_layout_and_switch():
    section = _typed_release_section()
    for name in (
        "release-<key>.json",
        "skypane-<key>-<tag>.bin",
        "SKYPANE_ENABLE_SECOND_HARDWARE",
        "exactly `1`",
        "skipped <tag> [<key>]: hardware type not available here",
    ):
        assert name in section, name


def test_deploy_readme_lift_runbook_is_owner_only_and_ends_in_a_deploy():
    section = _typed_release_section()
    start = section.index("#### Lifting the second-hardware switch")
    runbook = section[start:]
    assert runbook.count("SKYPANE_ENABLE_SECOND_HARDWARE") >= 2
    for phrase in (
        "only by the owner",
        "written confirmation",
        "workflow_dispatch",
        "`deploy.yml`",
        "no agent",
    ):
        assert phrase in runbook, phrase


def test_deploy_readme_claims_no_published_typed_release():
    section = _typed_release_section()
    assert "not yet published" in section
    assert "switch is closed" in section


def _signing_text():
    return (_REPO_ROOT / "firmware" / "SIGNING.md").read_text()


def test_signing_md_has_per_type_release_section():
    text = _signing_text()
    start = text.index("## Per-type releases")
    section = text[start:text.index("\n## ", start + 5)]
    for name in (
        "skypane-<key>-<tag>.bin",
        "release-<key>.json",
        "one RSA signing key",
        "build-ee02",
        "build-second",
        "check_production_config.sh built",
        "firmware-release.yml",
    ):
        assert name in section, name


def test_signing_md_documents_mac_signing():
    text = _signing_text()
    assert "fw_publish_signed.py" in text
    assert "--dry-run" in text
    assert "## Releasing (signing on the Mac)" in text
    assert "gh secret set FW_SIGNING_KEY" not in text
    assert "firmware-signing" not in text


def test_firmware_releases_section_describes_the_manual_path():
    text = _text()
    start = text.index("## Firmware releases (OTA)")
    section = text[start:text.index("\n## ", start + 5)]
    assert "fw_publish_signed.py" in section
    assert "deploy.yml" in section
    assert "reviewer approval" not in section
    assert "gh workflow run ci.yml" not in text
    assert "gh secret set FW_SIGNING_KEY" not in text


def test_documents_private_repository_setup():
    text = _text()
    start = text.index("## Private repository (GitHub Free plan)")
    assert start < text.index("## Secrets discipline")
    end = text.index("\n## ", start + 1)
    section = text[start:end]
    for needle in (
        "deploy.yml",
        "fw_publish_signed.py",
        "CI_RUNS_ON",
        "branch protection",
        "environments",
    ):
        assert needle in section, needle
    assert "reviewer approval" not in section.lower()


def test_ci_paths_section_states_what_skips_and_what_never_does():
    text = _text()
    assert "Which commits start CI" in text
    assert "hardware/cad" in text
    assert "ci_sha" in text
    assert "Lint, test, coverage, attribution" in text
    assert "docs-only tip" not in text


def test_readme_no_longer_documents_a_live_frame_cut_off():
    text = _text()
    assert "--record-clean-since" not in text
    assert "repair_live_battery_history" not in text
    assert "Recording the clean cut-off date" not in text


def _history_maintenance_section():
    text = _text()
    start = text.index("## History maintenance")
    return text[start:text.index("\n## ", start + 1)]


def test_history_maintenance_runbook_orders_dry_run_before_enable():
    section = _history_maintenance_section()
    dry_run = section.index("--dry-run")
    enable = section.index("systemctl enable --now skypane-history-maintenance.timer")
    assert dry_run < enable
    assert "sudo -u skypane" in section
    assert "-I server/history_maintenance.py" in section


_ARCHITECTURE = _REPO_ROOT / "ARCHITECTURE.md"
_ROLLOUT = (
    _REPO_ROOT / ".planning" / "workstreams" / "v1-3" / "phases"
    / "73-fleet-aware-update-policy-and-release-safety" / "73-ROLLOUT.md")
_MAC_PATTERN = re.compile(r"\b[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}\b")
_POLICY_HEADING = "### Recommended release, pause and breaker"


def _flat(text):
    """The text with every run of whitespace (line breaks included) as one
    space, so a needle does not depend on where a line was wrapped."""
    return " ".join(text.split())


def _policy_section():
    text = _text()
    start = text.index(_POLICY_HEADING)
    ends = [text.find(marker, start + 1) for marker in ("\n### ", "\n## ")]
    return text[start:min(end for end in ends if end != -1)]


def _assert_all_present(text, needles):
    flat = _flat(text)
    for needle in needles:
        assert needle in flat, needle


def test_release_policy_runbook_names_every_brake():
    _assert_all_present(_policy_section(), (
        "Promote", "Cancel promotion", "Pause", "Resume", "Critical", "Retry",
        "Frames in error", "Breaker", "72 hours", "3700 mV", "3 counted attempts",
        "two different owners", "quiet hours",
        "installs anything it was not offered",
    ))


def test_release_policy_runbook_covers_rollback_and_gate():
    section = _policy_section()
    _assert_all_present(section, (
        "Nothing in this change deploys anything", "baseline-measurement gate",
        "active schedule", "3 fresh attempts", "drops it on its next registry write",
        "offered again to every frame", "fail type-wide again",
        "open the Versions page again", "private state",
        "64 releases and 512 frame rows",
    ))
    # "Rolling back" points the operator at this subsection.
    text = _text()
    rolling_back = text[text.index("## Rolling back"):].split("\n## ", 2)[0]
    assert "Recommended release, pause and breaker" in rolling_back


def test_release_policy_runbook_never_offers_postponement():
    lowered = _policy_section().lower()
    for word in ("postpone", "postponed until", "later button"):
        assert word not in lowered


def test_release_policy_runbook_has_placeholders_only():
    section = _policy_section()
    assert "<companion-host>" in section
    assert ".ovh" not in section
    assert not _MAC_PATTERN.search(section)
    assert "root@" not in section


def test_the_deploy_docs_say_the_update_policy_triggers_no_deploy():
    section = _policy_section()
    assert "Nothing in this change deploys anything" in section
    assert "No workflow is triggered" in _flat(section)
    # The deploy stays the one manual workflow documented elsewhere.
    assert "Production deploy (started by hand)" in _text()


def test_rollout_runbook_exists_with_its_required_sections():
    assert _ROLLOUT.is_file()
    headings = [
        line for line in _ROLLOUT.read_text().splitlines() if line.startswith("## ")]
    for word in (
        "Nothing is deployed", "Caveats", "Migration notes", "Operator steps on ship day",
        "Pause, breaker and critical", "Rolling back", "Frames in error",
        "Verification checklist",
    ):
        assert any(word in heading for heading in headings), word


def test_rollout_runbook_states_the_gate_and_the_caveats():
    _assert_all_present(_ROLLOUT.read_text(), (
        "Phase 47.1 gate", "explicit release", "No workflow was triggered",
        "3 fresh attempts", "loses the new policy",
        "a pause that coincides with the scheduled release is lost",
        "fail for the whole type again", "private state",
        "No type has a promoted release on ship day",
        "does not cancel the offer for the other frames of the type",
        "they never fail the type", "Forward-only and expand-only",
        "An empty policy is never written", "64 versions", "512 frame rows",
        "3700 mV", "never reaches a frame in quiet hours",
    ))


def test_rollout_runbook_has_no_postponement_and_no_private_values():
    text = _ROLLOUT.read_text()
    flat = _flat(text)
    assert "postponed until" not in flat.lower()
    assert "There is no Later button and no postponement" in flat
    assert "<public-host>" in text and "<companion-host>" in text
    assert not _MAC_PATTERN.search(text)
    assert ".ovh" not in text


def test_architecture_describes_the_release_policy():
    text = _ARCHITECTURE.read_text()
    for needle in (
        "offer_policy", "update_settings", "frame_update", "firmware_frames",
        "release_policy", "software_actions", "frame_settings", "update_mode",
        "3700 mV",
    ):
        assert needle in text, needle
    assert "An offer is not subject to quiet hours or display-off." not in text


def test_readme_documents_per_frame_calibration():
    text = _text()
    assert "### Per-frame screen calibration" in text
    for needle in ("frame_window:<mac>", "frame_calibration_until:<mac>", "no migration"):
        assert needle in text, needle
    assert "Finish any calibration screen first" in text
    assert not _MAC_PATTERN.search(text)


def test_rolling_back_points_to_the_calibration_section():
    text = _text()
    start = text.index("## Rolling back")
    assert "Per-frame screen calibration" in text[start:start + 400]
