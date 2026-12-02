# SPDX-License-Identifier: AGPL-3.0-only
"""A reference X-Diag formatter in C and the server parser agree.

The firmware has no X-Diag formatter yet, so this test carries a small C
reference formatter that follows the grammar contract: it clamps every
number to the bound the server states, emits keys in grammar order, emits at
most the newest four ring entries and leaves out any token that is not in
its vocabulary. It is compiled with the host C compiler and its output goes
through `parse_diag`, so a grammar, vocabulary or size-cap drift between the
two languages fails here. When the firmware has its own formatter file, that
file is compiled instead with the same assertions.

The formatter takes tokens as checked strings only: it has no parameter that
could carry a network name or an address.
"""
import os
import re
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server.diag_report import (  # noqa: E402
    DIAG_MAX_BYTES,
    FIELDS,
    RING_MAX_ENTRIES,
    STAGE_TOKENS,
    STEP_TOKENS,
    parse_diag,
)

FORMATTER = r"""
#include <stddef.h>
#include <stdio.h>
#include <string.h>

#define FP_DIAG_MAX_LEN 256
#define FP_DIAG_RING_MAX 4
#define FP_DIAG_RING_IN 8
#define FP_DIAG_COUNT(a) (sizeof(a) / sizeof((a)[0]))

static const char *const FP_DIAG_STEPS[] = {
    "wifi", "http", "status", "json", "download", "verify", "blit", "auth",
    "enrol", "secret", "config", "reset", "deadline", "nvs", "ota",
};
static const char *const FP_DIAG_STAGES[] = {
    "none", "boot",
    "wifi", "http", "status", "json", "download", "verify", "blit", "auth",
    "enrol", "secret", "config", "reset", "deadline", "nvs", "ota",
};

/* A negative number or a NULL token means "not known": the key is left out. */
typedef struct {
    const char *crash_stage;
    long long reset_reason;
    long long reset_count;
    long long heap_min;
    long long psram_min;
    long long wifi_reason;
    long long wifi_channel;
    long long panel_busy;
    long long panel_driver;
    int ring_len;
    const char *ring_step[FP_DIAG_RING_IN];
    long long ring_backoff[FP_DIAG_RING_IN];
} fp_diag_t;

typedef struct {
    char *out;
    size_t cap;
    size_t len;
} fp_buf_t;

static fp_diag_t fp_diag_unknown(void) {
    fp_diag_t d;
    memset(&d, 0, sizeof d);
    d.crash_stage = NULL;
    d.reset_reason = d.reset_count = d.heap_min = d.psram_min = -1;
    d.wifi_reason = d.wifi_channel = d.panel_busy = d.panel_driver = -1;
    d.ring_len = 0;
    return d;
}

static int fp_diag_in(const char *const *set, size_t n, const char *s) {
    size_t i;
    if (s == NULL) return 0;
    for (i = 0; i < n; i++) {
        if (strcmp(set[i], s) == 0) return 1;
    }
    return 0;
}

static unsigned long long fp_diag_clamp(long long v, unsigned long long bound) {
    unsigned long long u = (unsigned long long)v;
    return u > bound ? bound : u;
}

static void fp_diag_commit(fp_buf_t *b, int n) {
    if (n > 0 && b->len + (size_t)n < b->cap) {
        b->len += (size_t)n;
    } else {
        b->out[b->len] = '\0';
    }
}

static void fp_diag_uint(fp_buf_t *b, const char *key, long long v,
                         unsigned long long bound) {
    int n;
    if (v < 0) return;
    n = snprintf(b->out + b->len, b->cap - b->len, ";%s=%llu", key,
                 fp_diag_clamp(v, bound));
    fp_diag_commit(b, n);
}

static void fp_diag_token(fp_buf_t *b, const char *key, const char *token,
                          const char *const *set, size_t n_set) {
    int n;
    if (!fp_diag_in(set, n_set, token)) return;
    n = snprintf(b->out + b->len, b->cap - b->len, ";%s=%s", key, token);
    fp_diag_commit(b, n);
}

static void fp_diag_ring(fp_buf_t *b, const fp_diag_t *d) {
    int pick[FP_DIAG_RING_MAX];
    int count = 0;
    int i, k;
    for (i = d->ring_len - 1; i >= 0 && count < FP_DIAG_RING_MAX; i--) {
        if (fp_diag_in(FP_DIAG_STEPS, FP_DIAG_COUNT(FP_DIAG_STEPS),
                       d->ring_step[i]) && d->ring_backoff[i] >= 0) {
            pick[count++] = i;
        }
    }
    for (k = count - 1; k >= 0; k--) {
        const char *lead = (k == count - 1) ? ";fw=" : ",";
        int n = snprintf(b->out + b->len, b->cap - b->len, "%s%s:%llu", lead,
                         d->ring_step[pick[k]],
                         fp_diag_clamp(d->ring_backoff[pick[k]], 65535ULL));
        fp_diag_commit(b, n);
    }
}

static size_t fp_diag_format(char *out, size_t cap, const fp_diag_t *d) {
    fp_buf_t b;
    int n;
    b.out = out;
    b.cap = cap;
    b.len = 0;
    n = snprintf(out, cap, "v=1");
    fp_diag_commit(&b, n);
    fp_diag_token(&b, "cs", d->crash_stage, FP_DIAG_STAGES,
                  FP_DIAG_COUNT(FP_DIAG_STAGES));
    fp_diag_uint(&b, "rr", d->reset_reason, 31ULL);
    fp_diag_uint(&b, "rc", d->reset_count, 65535ULL);
    fp_diag_uint(&b, "hi", d->heap_min, 1048576ULL);
    fp_diag_uint(&b, "hp", d->psram_min, 33554432ULL);
    fp_diag_uint(&b, "wr", d->wifi_reason, 255ULL);
    fp_diag_uint(&b, "ch", d->wifi_channel, 14ULL);
    fp_diag_uint(&b, "pb", d->panel_busy, 65535ULL);
    fp_diag_uint(&b, "pd", d->panel_driver, 65535ULL);
    fp_diag_ring(&b, d);
    return b.len;
}
"""

DRIVER = r"""
static void emit(const fp_diag_t *d) {
    char out[FP_DIAG_MAX_LEN + 1];
    fp_diag_format(out, sizeof out, d);
    puts(out);
}

int main(void) {
    fp_diag_t d = fp_diag_unknown();
    int i;

    /* 0: typical healthy wake */
    d.crash_stage = "none"; d.reset_reason = 8; d.reset_count = 0;
    d.heap_min = 61440; d.psram_min = 7340032; d.wifi_reason = 0;
    d.wifi_channel = 6; d.panel_busy = 0; d.panel_driver = 0;
    emit(&d);

    /* 1: crash with two failed wakes */
    d.crash_stage = "download"; d.reset_reason = 7; d.reset_count = 3;
    d.ring_len = 2;
    d.ring_step[0] = "wifi"; d.ring_backoff[0] = 1;
    d.ring_step[1] = "http"; d.ring_backoff[1] = 2;
    emit(&d);

    /* 2: clamped worst case */
    d.crash_stage = "deadline"; d.reset_reason = 4294967295LL;
    d.reset_count = 4294967295LL; d.heap_min = 4294967295LL;
    d.psram_min = 4294967295LL; d.wifi_reason = 4294967295LL;
    d.wifi_channel = 4294967295LL; d.panel_busy = 4294967295LL;
    d.panel_driver = 4294967295LL;
    d.ring_len = 4;
    for (i = 0; i < 4; i++) {
        d.ring_step[i] = (i % 2 == 0) ? "deadline" : "download";
        d.ring_backoff[i] = 4294967295LL;
    }
    emit(&d);

    /* 3: a ring of six entries, only the newest four are emitted */
    d = fp_diag_unknown();
    d.ring_len = 6;
    d.ring_step[0] = "wifi";   d.ring_backoff[0] = 10;
    d.ring_step[1] = "http";   d.ring_backoff[1] = 11;
    d.ring_step[2] = "status"; d.ring_backoff[2] = 12;
    d.ring_step[3] = "json";   d.ring_backoff[3] = 13;
    d.ring_step[4] = "blit";   d.ring_backoff[4] = 14;
    d.ring_step[5] = "ota";    d.ring_backoff[5] = 15;
    emit(&d);

    /* 4: out-of-vocabulary tokens are never emitted */
    d = fp_diag_unknown();
    d.crash_stage = "livingroom"; d.wifi_reason = 15;
    d.ring_len = 3;
    d.ring_step[0] = "wifi";     d.ring_backoff[0] = 1;
    d.ring_step[1] = "my-ssid";  d.ring_backoff[1] = 2;
    d.ring_step[2] = "download"; d.ring_backoff[2] = 3;
    emit(&d);

    /* 5: nothing known */
    d = fp_diag_unknown();
    emit(&d);
    return 0;
}
"""


@pytest.fixture(scope="module")
def c_headers(tmp_path_factory):
    cc = shutil.which("cc") or shutil.which("gcc")
    assert cc, "a host C compiler is required for the formatter cross-check"
    work = tmp_path_factory.mktemp("diag_formatter")
    src = work / "driver.c"
    src.write_text(FORMATTER + DRIVER)
    exe = work / "driver"
    subprocess.run(
        [cc, "-Wall", "-Wextra", "-std=c11", str(src), "-o", str(exe)],
        check=True,
    )
    out = subprocess.run([str(exe)], check=True, capture_output=True,
                         text=True).stdout
    return out.splitlines()


def _c_define(name):
    match = re.search(r"#define\s+%s\s+(\d+)" % name, FORMATTER)
    assert match is not None
    return int(match.group(1))


def _c_array(name):
    match = re.search(r"%s\[\] = \{(.*?)\};" % name, FORMATTER, re.S)
    assert match is not None
    return tuple(re.findall(r'"([^"]+)"', match.group(1)))


def _worst_case_length():
    total = len("v=1")
    for field in FIELDS:
        longest = max(field.tokens, key=len) if field.kind == "token" else str(field.bound)
        total += len(";") + len(field.key) + len("=") + len(longest)
    entry = len(max(STEP_TOKENS, key=len)) + len(":65535")
    return total + len(";fw=") + RING_MAX_ENTRIES * entry + (RING_MAX_ENTRIES - 1)


def test_cap_matches_the_server_constant():
    assert _c_define("FP_DIAG_MAX_LEN") == DIAG_MAX_BYTES
    assert _c_define("FP_DIAG_RING_MAX") == RING_MAX_ENTRIES


def test_formatter_vocabularies_equal_the_server_ones():
    assert _c_array("FP_DIAG_STEPS") == STEP_TOKENS
    assert _c_array("FP_DIAG_STAGES") == STAGE_TOKENS


def test_typical_header_is_accepted_with_its_values(c_headers):
    report = parse_diag(c_headers[0])
    assert report is not None
    assert report.columns == {
        "diag_crash_stage": "none", "diag_reset_reason": 8,
        "diag_reset_count": 0, "diag_heap_min": 61440,
        "diag_psram_min": 7340032, "diag_wifi_reason": 0,
        "diag_wifi_channel": 6, "diag_panel_busy": 0, "diag_panel_driver": 0,
    }
    assert report.failed_wakes == ()


def test_crash_header_is_accepted_with_its_ring(c_headers):
    report = parse_diag(c_headers[1])
    assert report is not None
    assert report.columns["diag_crash_stage"] == "download"
    assert report.columns["diag_reset_count"] == 3
    assert report.failed_wakes == (("wifi", 1), ("http", 2))


def test_clamped_worst_case_is_147_bytes_and_accepted(c_headers):
    worst = c_headers[2]
    assert len(worst) == _worst_case_length() == 147 <= DIAG_MAX_BYTES
    report = parse_diag(worst)
    assert report is not None
    assert report.columns["diag_reset_reason"] == 31
    assert report.columns["diag_psram_min"] == 33_554_432
    assert report.columns["diag_wifi_channel"] == 14
    assert report.failed_wakes == (
        ("deadline", 65535), ("download", 65535),
        ("deadline", 65535), ("download", 65535))


def test_a_ring_of_six_emits_only_the_newest_four(c_headers):
    report = parse_diag(c_headers[3])
    assert report is not None
    assert report.failed_wakes == (
        ("status", 12), ("json", 13), ("blit", 14), ("ota", 15))


def test_out_of_vocabulary_tokens_are_left_out_and_never_emitted(c_headers):
    line = c_headers[4]
    assert "livingroom" not in line and "my-ssid" not in line
    report = parse_diag(line)
    assert report is not None
    assert report.columns == {"diag_wifi_reason": 15}
    assert report.failed_wakes == (("wifi", 1), ("download", 3))


def test_a_formatter_with_nothing_to_report_is_a_valid_empty_header(c_headers):
    assert c_headers[5] == "v=1"
    report = parse_diag(c_headers[5])
    assert report is not None and report.columns == {}
