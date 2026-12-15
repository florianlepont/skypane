/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "dns_reply.h"

#include <string.h>

#define HDR_LEN     12u
#define ANSWER_LEN  16u /* name pointer, type, class, TTL, length, IPv4 */
#define FLAG_QR     0x80u /* first flags byte */
#define FLAG_AA     0x04u
#define FLAG_RD     0x01u
#define OPCODE_MASK 0x78u
#define CLASS_IN    1u

static uint16_t get16(const uint8_t *p)
{
    return (uint16_t)((p[0] << 8) | p[1]);
}

static void put16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v >> 8);
    p[1] = (uint8_t)v;
}

/* Reads the name at req[*off] into name (dot-separated) and moves *off
 * past it. False on a label past end, a label over 63 bytes, a
 * compression pointer or a name over FP_DNS_NAME_CAP. The root name gives
 * an empty string. */
static int read_name(const uint8_t *req, size_t end, size_t *off,
                     char name[FP_DNS_NAME_CAP])
{
    size_t at = *off;
    size_t len = 0;
    name[0] = 0;
    while (at < end) {
        size_t label = req[at];
        if (label == 0) {
            *off = at + 1;
            return 1;
        }
        if (label > 63 || at + 1 + label >= end ||
            len + label + 1 >= FP_DNS_NAME_CAP) {
            return 0;
        }
        if (len > 0) {
            name[len++] = '.';
        }
        memcpy(name + len, req + at + 1, label);
        len += label;
        name[len] = 0;
        at += 1 + label;
    }
    return 0;
}

static void put_answer(uint8_t *a, size_t name_off, uint32_t addr_be)
{
    put16(a, (uint16_t)(0xC000u | name_off));
    put16(a + 2, FP_DNS_QTYPE_A);
    put16(a + 4, CLASS_IN);
    a[6] = (uint8_t)(FP_DNS_TTL_S >> 24);
    a[7] = (uint8_t)(FP_DNS_TTL_S >> 16);
    a[8] = (uint8_t)(FP_DNS_TTL_S >> 8);
    a[9] = (uint8_t)FP_DNS_TTL_S;
    put16(a + 10, 4);
    memcpy(a + 12, &addr_be, 4); /* already in network byte order */
}

int fp_dns_reply(const uint8_t *req, size_t req_len, uint8_t *out,
                 size_t cap, fp_dns_lookup_t lookup, fp_dns_note_t note,
                 void *ctx)
{
    if (!req || !out || req_len < HDR_LEN ||
        (req[2] & (FLAG_QR | OPCODE_MASK)) != 0) {
        return -1;
    }
    uint16_t qd = get16(req + 4);
    if (qd == 0 || qd > FP_DNS_MAX_QUESTIONS) {
        return -1;
    }
    size_t name_off[FP_DNS_MAX_QUESTIONS];
    uint32_t addr[FP_DNS_MAX_QUESTIONS];
    size_t off = HDR_LEN;
    uint16_t answers = 0;
    for (uint16_t i = 0; i < qd; i++) {
        char name[FP_DNS_NAME_CAP];
        size_t start = off;
        if (!read_name(req, req_len, &off, name) || off + 4 > req_len) {
            return -1;
        }
        uint16_t qtype = get16(req + off);
        uint16_t qclass = get16(req + off + 2);
        off += 4;
        if (note) {
            note(name, qtype, ctx);
        }
        uint32_t a = 0;
        if (qtype == FP_DNS_QTYPE_A && qclass == CLASS_IN && lookup) {
            a = lookup(name, ctx);
        }
        if (a != 0) {
            name_off[answers] = start;
            addr[answers] = a;
            answers++;
        }
    }
    size_t len = off + (size_t)answers * ANSWER_LEN;
    if (len > cap) {
        return -1;
    }
    memcpy(out, req, off);
    out[2] = (uint8_t)(FLAG_QR | FLAG_AA | (req[2] & FLAG_RD));
    out[3] = 0; /* no recursion offered, NOERROR */
    put16(out + 6, answers);
    put16(out + 8, 0);
    put16(out + 10, 0);
    for (uint16_t i = 0; i < answers; i++) {
        put_answer(out + off + (size_t)i * ANSWER_LEN, name_off[i], addr[i]);
    }
    return (int)len;
}
