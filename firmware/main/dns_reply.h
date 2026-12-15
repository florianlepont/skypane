/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The reply the setup window's DNS server sends to one query. Every A
 * question for which lookup gives an address gets one answer; every other
 * question (AAAA, HTTPS, ...) gets none, and the reply stays a success
 * (NOERROR, no data), which a phone reads as "no IPv6 here" rather than as
 * a broken resolver. The query's authority and additional sections (the
 * EDNS record phones add) are not copied: the answers follow the
 * questions directly, as RFC 1035 orders the sections. Pure C11, no
 * ESP-IDF: host-tested by firmware/tests/test_dns_reply.c; dns_server.c
 * calls it once per received datagram. */
#pragma once

#include <stddef.h>
#include <stdint.h>

#define FP_DNS_QTYPE_A    1u
#define FP_DNS_QTYPE_AAAA 28u
#define FP_DNS_QTYPE_HTTPS 65u
#define FP_DNS_MAX_QUESTIONS 4
#define FP_DNS_NAME_CAP   128
#define FP_DNS_TTL_S      60u

/* Address to answer name with, in network byte order; 0 = no answer. */
typedef uint32_t (*fp_dns_lookup_t)(const char *name, void *ctx);

/* Called once per parsed question, for the serial log; may be NULL. */
typedef void (*fp_dns_note_t)(const char *name, uint16_t qtype, void *ctx);

/* Writes the reply to req into out. Returns its length, or -1 when the
 * datagram gets no reply (too short, not a standard query, already a
 * response, no question or more than FP_DNS_MAX_QUESTIONS, a malformed or
 * compressed question name, or a reply that would not fit in cap). */
int fp_dns_reply(const uint8_t *req, size_t req_len, uint8_t *out,
                 size_t cap, fp_dns_lookup_t lookup, fp_dns_note_t note,
                 void *ctx);
