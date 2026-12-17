# SPDX-License-Identifier: AGPL-3.0-only
"""deploy/tests/test_caddyfile.py -- render_caddyfile.sh + HSTS.

Runs render_caddyfile.sh as a real subprocess (it is a shell script, not
Python) and parses the rendered text. No caddy binary is invoked (there is
none on the pytest runner) -- deploy/render_caddyfile.sh's own syntax is
checked separately with `bash -n`, and the real `caddy validate` only ever
runs on the VPS inside activate.sh.
"""

import re
import shlex
import subprocess
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_SCRIPT = _REPO_ROOT / "deploy" / "render_caddyfile.sh"
_TEMPLATE = _REPO_ROOT / "deploy" / "Caddyfile"


def _render(public_host, companion_host, template=None):
    return subprocess.run(
        ["bash", str(_SCRIPT), str(template or _TEMPLATE), public_host, companion_host],
        capture_output=True,
        text=True,
        timeout=10,
    )


def _site_blocks(text):
    """Split rendered Caddyfile text into {site-address: block-body}.

    A site block opens with a line ending in " {" at column 0 (never
    indented — Caddyfile site addresses are always column 0) and closes at
    the matching column-0 "}", tracked by brace depth so a nested `log { }`
    block does not end the outer block early.
    """
    blocks = {}
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^(\S+) \{$", lines[i])
        if m:
            address = m.group(1)
            depth = 1
            body = []
            i += 1
            while i < len(lines) and depth > 0:
                if lines[i].rstrip().endswith("{"):
                    depth += 1
                elif lines[i].strip() == "}":
                    depth -= 1
                    if depth == 0:
                        break
                body.append(lines[i])
                i += 1
            blocks[address] = "\n".join(body)
        i += 1
    return blocks


def test_renders_both_hostnames_into_site_lines():
    result = _render("pub.example.org", "cfg.example.org")
    assert result.returncode == 0, result.stderr
    blocks = _site_blocks(result.stdout)
    assert "pub.example.org" in blocks
    assert "cfg.example.org" in blocks
    # The companion line must not be corrupted by the device substitution
    # (the device anchor is a substring of the companion anchor).
    assert "config-cfg.example.org" not in result.stdout
    assert "config-pub.example.org" not in result.stdout


def test_each_site_block_carries_hsts_no_preload_no_include_subdomains():
    result = _render("pub.example.org", "cfg.example.org")
    assert result.returncode == 0, result.stderr
    blocks = _site_blocks(result.stdout)
    assert len(blocks) == 2
    for address, body in blocks.items():
        assert 'header Strict-Transport-Security "max-age=31536000"' in body, address
    # Comments may explain the *absence* of preload/includeSubDomains
    # without that mention counting as the directive itself -- only
    # non-comment lines matter here.
    non_comment_lines = "\n".join(
        line for line in result.stdout.splitlines() if not line.strip().startswith("#")
    )
    assert "preload" not in non_comment_lines
    assert "includeSubDomains" not in non_comment_lines


def test_reverse_proxy_targets_unchanged():
    result = _render("pub.example.org", "cfg.example.org")
    blocks = _site_blocks(result.stdout)
    assert "reverse_proxy 127.0.0.1:8642" in blocks["pub.example.org"]
    assert "reverse_proxy 127.0.0.1:8643" in blocks["cfg.example.org"]


def test_rejects_hostname_with_space():
    result = _render("a b", "cfg.example.org")
    assert result.returncode != 0
    assert result.stdout == ""


def test_rejects_hostname_with_semicolon_injection():
    result = _render("x;rm -rf /", "cfg.example.org")
    assert result.returncode != 0
    assert result.stdout == ""


def test_rejects_hostname_with_command_substitution_dollar():
    result = _render("$(id)", "cfg.example.org")
    assert result.returncode != 0
    assert result.stdout == ""


def test_rejects_hostname_with_command_substitution_backtick():
    result = _render("`id`", "cfg.example.org")
    assert result.returncode != 0
    assert result.stdout == ""


def test_rejects_empty_public_host():
    result = _render("", "cfg.example.org")
    assert result.returncode != 0
    assert result.stdout == ""


def test_rejects_empty_companion_host():
    result = _render("pub.example.org", "")
    assert result.returncode != 0
    assert result.stdout == ""


def test_rejects_bad_companion_host_even_when_public_host_is_valid():
    result = _render("pub.example.org", "x;rm -rf /")
    assert result.returncode != 0
    assert result.stdout == ""


def test_never_sources_or_reads_the_env_file():
    script_text = _SCRIPT.read_text()
    # No `source`/`. ` include of any file, and no literal reference to
    # the operator's env filename anywhere in the script.
    assert not re.search(r"(^|[^A-Za-z_])(source|\. )\s+\S*env", script_text, re.MULTILINE)
    assert "skypane.env" not in script_text


def test_script_is_executable():
    assert _SCRIPT.stat().st_mode & 0o111 == 0o111


def test_missing_template_fails_cleanly():
    result = _render("pub.example.org", "cfg.example.org", template=_REPO_ROOT / "deploy" / "does-not-exist")
    assert result.returncode != 0
    assert result.stdout == ""


def test_rendered_output_is_an_importable_site_snippet():
    # The output is imported into the shared host Caddyfile through
    # `import sites/*.caddy`; a global options block (a bare `{` opening
    # at column 0) is only legal at the top of the host file and would
    # break every site on the box, not just SkyPane's.
    r = _render("pub.example.org", "cfg.example.org")
    assert r.returncode == 0, r.stderr
    code_lines = [ln for ln in r.stdout.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    assert code_lines, "rendered snippet is empty"
    assert not any(ln.strip() == "{" for ln in code_lines if not ln.startswith((" ", "\t")))
    assert not any(ln.startswith("import ") for ln in code_lines)
    assert set(_site_blocks(r.stdout)) == {"pub.example.org", "cfg.example.org"}


def _non_comment_lines(body):
    return [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]


def test_companion_block_carries_exactly_one_encode_directive():
    result = _render("pub.example.org", "cfg.example.org")
    assert result.returncode == 0, result.stderr
    blocks = _site_blocks(result.stdout)
    non_comment = _non_comment_lines(blocks["cfg.example.org"])
    encode_lines = [ln for ln in non_comment if ln == "encode zstd gzip"]
    assert len(encode_lines) == 1, non_comment


def test_device_block_carries_no_encode_directive():
    result = _render("pub.example.org", "cfg.example.org")
    assert result.returncode == 0, result.stderr
    blocks = _site_blocks(result.stdout)
    non_comment = _non_comment_lines(blocks["pub.example.org"])
    assert not any(ln.split()[0] == "encode" for ln in non_comment), non_comment


def test_companion_log_drops_callback_query_values():
    """The companion access log blanks the sign-in callback query values,
    the welcome link's claim token and code (query or short /c/ path), the
    wizard's address hint, and drops the redirect Location that repeats it.

    The rendered filter's expression is applied here with Python's `re`,
    which reads this RE2 subset the same way; the real `caddy validate`
    runs on the VPS inside deploy/activate.sh.
    """
    result = _render("pub.example.org", "cfg.example.org")
    assert result.returncode == 0, result.stderr
    blocks = _site_blocks(result.stdout)
    lines = _non_comment_lines(blocks["cfg.example.org"])
    assert "format filter {" in lines
    assert "wrap json" in lines
    regexp = [ln for ln in lines if ln.startswith("request>uri regexp ")]
    assert len(regexp) == 1, lines
    pattern, replacement = shlex.split(regexp[0])[2:]
    replacement = replacement.replace("${1}", r"\g<1>")
    cases = {
        "/c/K7QF2M9X": "/c/-",
        "/welcome?c=AB12CD34&t=SECRET&z=2": "/welcome?c=-&t=-&z=2",
        "/callback?code=XYZ&state=S1&error_description=bad": (
            "/callback?code=-&state=-&error_description=-"),
        "/login/auth0?next=/welcome/claim&login_hint=a%40b.fr": (
            "/login/auth0?next=/welcome/claim&login_hint=-"),
        "/start/place?tc=1": "/start/place?tc=1",
    }
    for uri, logged in cases.items():
        assert re.sub(pattern, replacement, uri) == logged, uri
    assert "resp_headers>Location delete" in lines
    assert "format json" not in lines


def test_device_log_drops_telemetry_headers_and_keeps_file_output():
    result = _render("pub.example.org", "cfg.example.org")
    blocks = _site_blocks(result.stdout)
    lines = _non_comment_lines(blocks["pub.example.org"])
    assert "format filter {" in lines
    assert "wrap json" in lines
    assert "request>headers>X-Diag delete" in lines
    assert "request>headers>X-Wake-Stats delete" in lines
    assert any(ln.startswith("output file /opt/skypane/state/caddy-access.log") for ln in lines)
    assert "roll_size 10MiB" in lines
    assert "roll_keep 5" in lines


_ENV_EXAMPLE = _REPO_ROOT / "deploy" / "skypane.env.example"


def _env_lines():
    return _ENV_EXAMPLE.read_text().splitlines()


def test_env_example_documents_auth0_variables_with_placeholders():
    active = {}
    for line in _env_lines():
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            active[key] = value
    assert active["SKYPANE_AUTH0_DOMAIN"].startswith("<")
    assert active["SKYPANE_AUTH0_CLIENT_ID"].startswith("<")
    assert active["SKYPANE_AUTH0_CLIENT_SECRET"].startswith("<")
    text = _ENV_EXAMPLE.read_text()
    assert "SKYPANE_LEGACY_PASSWORD_LOGIN" not in text
    assert "SKYPANE_COMPANION_PASSWORD" not in text
    assert "SKYPANE_COMPANION_PUBLIC_URL" in text


def test_env_example_loopback_flag_is_only_commented_out():
    lines = [ln for ln in _env_lines() if "SKYPANE_AUTH0_ALLOW_INSECURE_LOOPBACK" in ln]
    assert lines
    assert all(ln.startswith("#") for ln in lines)
    text = _ENV_EXAMPLE.read_text()
    assert "NEVER" in text


def test_ops_endpoint_is_proxied_on_the_companion_host_only():
    blocks = _site_blocks(_render("pub.example.org", "cfg.example.org").stdout)
    companion = blocks["cfg.example.org"]
    assert "reverse_proxy /api/ops/* 127.0.0.1:8644" in companion
    assert "request_body /api/ops/*" in companion
    assert "max_size 1MB" in companion
    assert "/api/ops/" not in blocks["pub.example.org"]
