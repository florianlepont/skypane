/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the setup window's DNS replies
 * (firmware/main/dns_reply.c): the queries an iPhone sends when it joins
 * the frame's network (A, AAAA and HTTPS for captive.apple.com, with an
 * EDNS record) must get well-formed replies: one A answer placed right
 * after the questions, no data and no error for the other types. */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../main/dns_reply.h"

#define AP_ADDR_BE 0x0104A8C0u /* 192.168.4.1 as stored on a little-endian host */

static uint32_t lookup_all(const char *name, void *ctx)
{
    (void)name;
    (void)ctx;
    return AP_ADDR_BE;
}

static int notes;

static void count_note(const char *name, uint16_t qtype, void *ctx)
{
    (void)ctx;
    assert(strcmp(name, "captive.apple.com") == 0);
    assert(qtype == FP_DNS_QTYPE_A || qtype == FP_DNS_QTYPE_AAAA ||
           qtype == FP_DNS_QTYPE_HTTPS);
    notes++;
}

/* Header (id 0xBEEF, RD), one question for captive.apple.com, then an EDNS
 * OPT record in the additional section, as iOS sends it. */
static size_t make_query(uint8_t *q, uint16_t qtype, int with_edns)
{
    static const uint8_t name[] = { 7, 'c', 'a', 'p', 't', 'i', 'v', 'e',
                                    5, 'a', 'p', 'p', 'l', 'e',
                                    3, 'c', 'o', 'm', 0 };
    size_t n = 0;
    const uint8_t hdr[12] = { 0xBE, 0xEF, 0x01, 0x00, 0, 1, 0, 0, 0, 0,
                              0, (uint8_t)(with_edns ? 1 : 0) };
    memcpy(q, hdr, sizeof(hdr));
    n += sizeof(hdr);
    memcpy(q + n, name, sizeof(name));
    n += sizeof(name);
    q[n++] = (uint8_t)(qtype >> 8);
    q[n++] = (uint8_t)qtype;
    q[n++] = 0;
    q[n++] = 1;
    if (with_edns) {
        const uint8_t opt[11] = { 0, 0, 41, 0x05, 0xC0, 0, 0, 0, 0, 0, 0 };
        memcpy(q + n, opt, sizeof(opt));
        n += sizeof(opt);
    }
    return n;
}

static size_t question_end(void)
{
    return 12 + 19 + 4;
}

static void a_with_edns(void)
{
    uint8_t q[128], r[256];
    size_t qn = make_query(q, FP_DNS_QTYPE_A, 1);
    notes = 0;
    int n = fp_dns_reply(q, qn, r, sizeof(r), lookup_all, count_note, NULL);
    assert(notes == 1);
    assert(n == (int)(question_end() + 16));
    assert(r[0] == 0xBE && r[1] == 0xEF);
    assert((r[2] & 0x80) && (r[2] & 0x01) && (r[2] & 0x78) == 0);
    assert((r[3] & 0x0F) == 0);                  /* NOERROR */
    assert(r[4] == 0 && r[5] == 1);              /* one question */
    assert(r[6] == 0 && r[7] == 1);              /* one answer */
    assert(r[8] == 0 && r[9] == 0 && r[10] == 0 && r[11] == 0);
    const uint8_t *a = r + question_end();       /* straight after it */
    assert(a[0] == 0xC0 && a[1] == 12);          /* points at the name */
    assert(a[2] == 0 && a[3] == 1 && a[4] == 0 && a[5] == 1);
    assert(a[10] == 0 && a[11] == 4);
    assert(a[12] == 192 && a[13] == 168 && a[14] == 4 && a[15] == 1);
}

static void other_types_no_data(void)
{
    const uint16_t types[] = { FP_DNS_QTYPE_AAAA, FP_DNS_QTYPE_HTTPS };
    for (size_t i = 0; i < 2; i++) {
        uint8_t q[128], r[256];
        size_t qn = make_query(q, types[i], 1);
        int n = fp_dns_reply(q, qn, r, sizeof(r), lookup_all, NULL, NULL);
        assert(n == (int)question_end());        /* no garbage record */
        assert((r[2] & 0x80) && (r[3] & 0x0F) == 0);
        assert(r[6] == 0 && r[7] == 0);
        assert(r[10] == 0 && r[11] == 0);        /* EDNS not echoed */
    }
}

static void no_rule_no_answer(void)
{
    uint8_t q[128], r[256];
    size_t qn = make_query(q, FP_DNS_QTYPE_A, 0);
    int n = fp_dns_reply(q, qn, r, sizeof(r), NULL, NULL, NULL);
    assert(n == (int)question_end());
    assert(r[7] == 0);
}

static void refused(void)
{
    uint8_t q[128], r[256];
    size_t qn = make_query(q, FP_DNS_QTYPE_A, 0);
    assert(fp_dns_reply(q, 11, r, sizeof(r), lookup_all, NULL, NULL) == -1);
    assert(fp_dns_reply(q, qn, r, question_end() + 15, lookup_all, NULL,
                        NULL) == -1);            /* reply would not fit */
    q[2] |= 0x80;                                /* a response */
    assert(fp_dns_reply(q, qn, r, sizeof(r), lookup_all, NULL, NULL) == -1);
    q[2] = 0x08;                                 /* opcode 1 */
    assert(fp_dns_reply(q, qn, r, sizeof(r), lookup_all, NULL, NULL) == -1);
    q[2] = 0x01;
    q[5] = 0;                                    /* no question */
    assert(fp_dns_reply(q, qn, r, sizeof(r), lookup_all, NULL, NULL) == -1);
    q[5] = 5;                                    /* too many */
    assert(fp_dns_reply(q, qn, r, sizeof(r), lookup_all, NULL, NULL) == -1);
    q[5] = 1;
    q[12] = 0xC0;                                /* compressed name */
    assert(fp_dns_reply(q, qn, r, sizeof(r), lookup_all, NULL, NULL) == -1);
    q[12] = 60;                                  /* label past the end */
    assert(fp_dns_reply(q, 40, r, sizeof(r), lookup_all, NULL, NULL) == -1);
    size_t trunc = question_end() - 2;           /* type/class cut */
    q[12] = 7;
    assert(fp_dns_reply(q, trunc, r, sizeof(r), lookup_all, NULL, NULL) == -1);
}

static void two_questions(void)
{
    uint8_t q[128], r[256];
    size_t qn = make_query(q, FP_DNS_QTYPE_AAAA, 0);
    memcpy(q + qn, q + 12, 19 + 4);              /* same name again ... */
    q[qn + 19 + 1] = FP_DNS_QTYPE_A;             /* ... as type A */
    qn += 19 + 4;
    q[5] = 2;
    int n = fp_dns_reply(q, qn, r, sizeof(r), lookup_all, NULL, NULL);
    assert(n == (int)(qn + 16));
    assert(r[7] == 1);
    assert(r[qn] == 0xC0 && r[qn + 1] == question_end()); /* 2nd name */
}

int main(void)
{
    a_with_edns();
    other_types_no_data();
    no_rule_no_answer();
    refused();
    two_questions();
    printf("dns_reply: all tests passed\n");
    return 0;
}
