/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the stored form of a phone-entered network
 * (firmware/main/net_blob.c).
 * HOST_TEST_DEPS: creds.c */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../main/net_blob.h"

static void round_trip(const char *ssid, const char *pass)
{
    uint8_t blob[FP_NET_BLOB_MAX];
    size_t len = fp_net_blob_encode(ssid, pass, blob, sizeof blob);
    assert(len == 3 + strlen(ssid) + strlen(pass));
    char s[33];
    char p[65];
    assert(fp_net_blob_decode(blob, len, s, sizeof s, p, sizeof p));
    assert(strcmp(s, ssid) == 0);
    assert(strcmp(p, pass) == 0);
}

static void encode_cases(void)
{
    round_trip("home", "correct horse");
    round_trip("open cafe", ""); /* an open network */
    char ssid[33];
    char pass[64];
    memset(ssid, 'S', 32);
    ssid[32] = 0;
    memset(pass, 'p', 63);
    pass[63] = 0;
    round_trip(ssid, pass); /* both at their longest: FP_NET_BLOB_MAX */

    uint8_t blob[FP_NET_BLOB_MAX];
    assert(fp_net_blob_encode("", "password1", blob, sizeof blob) == 0);
    assert(fp_net_blob_encode("home", "short", blob, sizeof blob) == 0);
    assert(fp_net_blob_encode("bad\nssid", "password1", blob, sizeof blob) == 0);
    assert(fp_net_blob_encode("home", "password1", blob, 10) == 0);
    assert(fp_net_blob_encode(NULL, "password1", blob, sizeof blob) == 0);
}

static void expect_rejected(const uint8_t *blob, size_t len)
{
    char s[33];
    char p[65];
    memset(s, 'x', sizeof s);
    memset(p, 'x', sizeof p);
    assert(!fp_net_blob_decode(blob, len, s, sizeof s, p, sizeof p));
    for (size_t i = 0; i < sizeof s; i++) {
        assert(s[i] == 0);
    }
    for (size_t i = 0; i < sizeof p; i++) {
        assert(p[i] == 0);
    }
}

static void decode_rejects(void)
{
    uint8_t good[FP_NET_BLOB_MAX];
    size_t len = fp_net_blob_encode("home", "password1", good, sizeof good);
    assert(len > 0);

    uint8_t b[FP_NET_BLOB_MAX];
    memcpy(b, good, len);
    b[0] = 2; /* unknown version */
    expect_rejected(b, len);

    expect_rejected(good, len - 1); /* truncated */
    expect_rejected(good, 0);
    expect_rejected(NULL, len);

    memcpy(b, good, len);
    b[len] = 'x';
    expect_rejected(b, len + 1); /* trailing byte */

    memcpy(b, good, len);
    b[1] = 40; /* SSID length past the blob */
    expect_rejected(b, len);

    memcpy(b, good, len);
    b[2] = '\t'; /* control character in the SSID */
    expect_rejected(b, len);

    /* A password of 5 bytes is neither open nor WPA2-length. */
    uint8_t short_pass[] = {1, 1, 'h', 5, 'a', 'b', 'c', 'd', 'e'};
    expect_rejected(short_pass, sizeof short_pass);

    char s[32];
    char p[65];
    assert(!fp_net_blob_decode(good, len, s, sizeof s, p, sizeof p));
}

int main(void)
{
    encode_cases();
    decode_rejects();
    printf("test_net_blob: all cases passed\n");
    return 0;
}
