#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""scripts/vps_exec.py -- run one shell command on the VPS through the owner
command endpoint (deploy/README.md "Owner command endpoint").

Stdlib only. No credential is read or written here: the network proxy of
the cloud environment adds the Authorization header for /api/ops/. Prints
the command's stdout and stderr and exits with its exit code (124 on a
timeout, 2 when the endpoint refuses the request).

Usage: scripts/vps_exec.py [--timeout S] [--stdin-file F] -- COMMAND...
       scripts/vps_exec.py --health
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

DEFAULT_BASE_URL = "https://skypane.algernon.is"
HTTP_MARGIN_S = 30


def post_json(url, payload, timeout_s):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout_s) as response:
        return json.loads(response.read())


def get_json(url, timeout_s):
    with urllib.request.urlopen(url, timeout=timeout_s) as response:
        return json.loads(response.read())


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default=os.environ.get("SKYPANE_OPS_BASE_URL", DEFAULT_BASE_URL))
    parser.add_argument("--timeout", type=int, default=120, help="command timeout in seconds")
    parser.add_argument("--stdin-file", help="file sent to the command's stdin")
    parser.add_argument("--health", action="store_true", help="only check the token")
    parser.add_argument("command", nargs="*")
    return parser


def print_result(result):
    sys.stdout.write(result.get("stdout", ""))
    sys.stderr.write(result.get("stderr", ""))
    for stream in ("stdout", "stderr"):
        if result.get(stream + "_truncated"):
            sys.stderr.write("[vps_exec: %s truncated by the endpoint]\n" % stream)
    if result.get("timed_out"):
        sys.stderr.write("[vps_exec: timed out]\n")
        return 124
    return int(result.get("exit_code", 1))


def main(argv=None, post=post_json, get=get_json):
    args = build_parser().parse_args(argv)
    base = args.base_url.rstrip("/")
    try:
        if args.health:
            print(json.dumps(get(base + "/api/ops/health", HTTP_MARGIN_S)))
            return 0
        if not args.command:
            build_parser().error("a command is required")
        stdin = ""
        if args.stdin_file:
            with open(args.stdin_file, encoding="utf-8") as handle:
                stdin = handle.read()
        payload = {"command": " ".join(args.command), "timeout_s": args.timeout, "stdin": stdin}
        result = post(base + "/api/ops/exec", payload, args.timeout + HTTP_MARGIN_S)
    except urllib.error.HTTPError as error:
        sys.stderr.write("vps_exec: HTTP %d %s\n" % (error.code, error.read().decode("utf-8", "replace")))
        return 2
    return print_result(result)


if __name__ == "__main__":
    sys.exit(main())
