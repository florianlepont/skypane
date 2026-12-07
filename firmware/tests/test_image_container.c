/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* HOST_TEST_LIBS: -lz */
/* Host-side unit test for the image container reader.
 *
 * The golden fixtures in tests/fixtures/image_container/ are shared with the
 * Python decoder, so both sides must classify every file identically.
 * FIXTURE_DIR names that directory (run_host_tests.sh exports it); the test
 * exits non-zero if it is unset or a fixture cannot be read.
 *
 * The version 2 stream is inflated through the injected function backed by
 * the system zlib (raw inflate), the device build uses the ROM routine.
 *
 *   cc -fsanitize=address,undefined main/image_container.c \
 *      tests/test_image_container.c -lz -o /tmp/ti && \
 *      FIXTURE_DIR=tests/fixtures/image_container /tmp/ti
 */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <zlib.h>

#include "../main/image_container.h"

#define PANEL_W 1200u
#define PANEL_H 1600u
#define FULL_PAYLOAD 960000u
#define HEADER 24u

static const char *fixture_dir;

/* Raw inflate through zlib: bytes produced, or -1 on any failure, truncated
 * input, trailing input, or output that would not fit out_len. */
static int64_t zlib_inflate(void *ctx, uint8_t *out, size_t out_len,
                            const uint8_t *in, size_t in_len)
{
    (void)ctx;
    z_stream zs;
    memset(&zs, 0, sizeof zs);
    if (inflateInit2(&zs, -15) != Z_OK) {
        return -1;
    }
    zs.next_in = (Bytef *)(uintptr_t)in;
    zs.avail_in = (uInt)in_len;
    zs.next_out = out;
    zs.avail_out = (uInt)out_len;
    int rc = inflate(&zs, Z_FINISH);
    int64_t produced = (int64_t)zs.total_out;
    int clean = rc == Z_STREAM_END && zs.avail_in == 0;
    inflateEnd(&zs);
    return clean ? produced : -1;
}

/* A hostile routine that claims more bytes than it was allowed to write. */
static int64_t overclaiming_inflate(void *ctx, uint8_t *out, size_t out_len,
                                    const uint8_t *in, size_t in_len)
{
    (void)ctx;
    (void)in;
    (void)in_len;
    memset(out, 0, out_len);
    return (int64_t)out_len + 1;
}

static void die(const char *msg, const char *detail)
{
    fprintf(stderr, "test_image_container: %s%s%s\n", msg,
            detail != NULL ? ": " : "", detail != NULL ? detail : "");
    exit(1);
}

/* Exactly-sized heap copy so a sanitizer sees any read past `len`. */
static uint8_t *exact_copy(const uint8_t *src, size_t len)
{
    uint8_t *p = malloc(len > 0 ? len : 1);
    if (p == NULL) {
        die("out of memory", NULL);
    }
    if (len > 0) {
        memcpy(p, src, len);
    }
    return p;
}

static uint8_t *read_file(const char *name, size_t *len_out)
{
    char path[1024];
    if (snprintf(path, sizeof path, "%s/%s", fixture_dir, name) >=
        (int)sizeof path) {
        die("fixture path too long", name);
    }
    FILE *f = fopen(path, "rb");
    if (f == NULL) {
        die("cannot open fixture", path);
    }
    size_t cap = 4096, len = 0;
    uint8_t *buf = malloc(cap);
    if (buf == NULL) {
        die("out of memory", NULL);
    }
    for (;;) {
        if (len == cap) {
            cap *= 2;
            buf = realloc(buf, cap);
            if (buf == NULL) {
                die("out of memory", NULL);
            }
        }
        size_t n = fread(buf + len, 1, cap - len, f);
        if (n == 0) {
            break;
        }
        len += n;
    }
    fclose(f);
    uint8_t *exact = exact_copy(buf, len);
    free(buf);
    *len_out = len;
    return exact;
}

static imgc_status_t status_for_class(const char *cls)
{
    static const struct {
        const char *name;
        imgc_status_t status;
    } table[] = {
        {"ok", IMGC_OK},
        {"legacy", IMGC_LEGACY_OK},
        {"magic", IMGC_ERR_MAGIC},
        {"version", IMGC_ERR_VERSION},
        {"header_len", IMGC_ERR_HEADER_LEN},
        {"flags", IMGC_ERR_FLAGS},
        {"reserved", IMGC_ERR_RESERVED},
        {"pixel_format", IMGC_ERR_FORMAT},
        {"palette", IMGC_ERR_PALETTE},
        {"dimensions", IMGC_ERR_DIMENSIONS},
        {"length", IMGC_ERR_LENGTH},
        {"crc", IMGC_ERR_CRC},
        {"truncated", IMGC_ERR_TRUNCATED},
        {"inflate", IMGC_ERR_INFLATE},
    };
    for (size_t i = 0; i < sizeof table / sizeof table[0]; i++) {
        if (strcmp(table[i].name, cls) == 0) {
            return table[i].status;
        }
    }
    die("unknown expected class in manifest", cls);
    return IMGC_ERR_ARG;
}

static int view_is_zero(const imgc_view_t *v)
{
    return v->payload == NULL && v->payload_len == 0 && v->palette_id == 0 &&
           !v->legacy;
}

static uint32_t manifest_hex(const char *key)
{
    char path[1024];
    snprintf(path, sizeof path, "%s/manifest.txt", fixture_dir);
    FILE *f = fopen(path, "r");
    if (f == NULL) {
        die("cannot open manifest", path);
    }
    char line[512], k[64];
    unsigned value;
    while (fgets(line, sizeof line, f) != NULL) {
        if (sscanf(line, "%63s %x", k, &value) == 2 && strcmp(k, key) == 0) {
            fclose(f);
            return (uint32_t)value;
        }
    }
    fclose(f);
    die("manifest key missing", key);
    return 0;
}

/* A v2 case that decodes must equal the payload of the v1 twin fixture. */
static void check_decoded_v2(const imgc_view_t *view, imgc_status_t got,
                             const uint8_t *decoded, unsigned palette,
                             unsigned payload)
{
    assert(!view->legacy && view->payload == NULL);
    if (got != IMGC_OK) {
        return;
    }
    assert(view->palette_id == palette && view->payload_len == payload);
    size_t v1_len;
    uint8_t *v1 = read_file("valid_v1_8x4.bin", &v1_len);
    assert(v1_len == HEADER + payload);
    assert(memcmp(decoded, v1 + HEADER, payload) == 0);
    free(v1);
}

static void manifest_cases_match_the_declared_class(void)
{
    char path[1024];
    snprintf(path, sizeof path, "%s/manifest.txt", fixture_dir);
    FILE *f = fopen(path, "r");
    if (f == NULL) {
        die("cannot open manifest", path);
    }
    unsigned panel_w = 0, panel_h = 0;
    int cases = 0;
    char line[512];
    while (fgets(line, sizeof line, f) != NULL) {
        char file[256], cls[64], word[64];
        unsigned palette, payload, ow, oh;
        if (line[0] == '#' || line[0] == '\n') {
            continue;
        }
        if (sscanf(line, "panel %u %u", &panel_w, &panel_h) == 2) {
            continue;
        }
        if (sscanf(line, "%255s %63s %u %u", file, cls, &palette,
                   &payload) != 4 ||
            strstr(file, ".bin") == NULL) {
            continue;
        }
        unsigned w = panel_w, h = panel_h;
        if (sscanf(line, "%*s %*s %*u %*u %63s %u %u", word, &ow, &oh) == 3 &&
            strcmp(word, "panel_override") == 0) {
            w = ow;
            h = oh;
        }
        if (w == 0 || h == 0) {
            die("manifest case before panel line", file);
        }
        size_t len;
        uint8_t *body = read_file(file, &len);
        imgc_view_t view;
        memset(&view, 0xA5, sizeof view);
        imgc_status_t got = imgc_parse(body, len, w, h, &view);
        uint8_t *decoded = NULL;
        if (got == IMGC_V2_BODY) {
            assert(view.payload == NULL);
            decoded = malloc(view.payload_len);
            if (decoded == NULL) {
                die("out of memory", NULL);
            }
            got = imgc_decode(&view, decoded, view.payload_len, zlib_inflate,
                              NULL);
        }
        if (got != status_for_class(cls)) {
            fprintf(stderr, "%s: expected %s got status %d\n", file, cls,
                    (int)got);
            abort();
        }
        if (decoded != NULL) {
            check_decoded_v2(&view, got, decoded, palette, payload);
        } else if (got == IMGC_OK || got == IMGC_LEGACY_OK) {
            assert(view.palette_id == palette);
            assert(view.payload_len == payload);
            assert(view.legacy == (got == IMGC_LEGACY_OK));
            assert(view.payload >= body && view.payload + view.payload_len <=
                                               body + len);
        } else {
            assert(view_is_zero(&view));
        }
        free(decoded);
        free(body);
        cases++;
    }
    fclose(f);
    assert(cases >= 28);
}

static void crc32_matches_the_standard_check_value(void)
{
    const uint8_t digits[] = "123456789";
    assert(imgc_crc32(digits, 9) == 0xCBF43926u);
    assert(imgc_crc32(digits, 9) == manifest_hex("check_crc32"));
    assert(imgc_crc32(NULL, 0) == 0u);
}

static void fill_full_pattern(uint8_t *buf)
{
    static const uint8_t legal[6] = {0, 1, 2, 3, 5, 6};
    for (size_t i = 0; i < FULL_PAYLOAD; i++) {
        buf[i] = (uint8_t)((legal[(i * 5) % 6] << 4) | legal[(i * 3 + 1) % 6]);
    }
}

static void put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16);
    p[3] = (uint8_t)(v >> 24);
}

static void write_header(uint8_t *h, uint32_t payload_len, uint32_t crc)
{
    memset(h, 0, HEADER);
    memcpy(h, "SPIM", 4);
    h[4] = 1;
    h[5] = HEADER;
    h[8] = (uint8_t)PANEL_W;
    h[9] = (uint8_t)(PANEL_W >> 8);
    h[10] = (uint8_t)PANEL_H;
    h[11] = (uint8_t)(PANEL_H >> 8);
    h[12] = 1;
    h[13] = 1;
    put32(h + 16, payload_len);
    put32(h + 20, crc);
}

static void full_size_legacy_and_container(void)
{
    uint8_t *pattern = malloc(FULL_PAYLOAD + 1);
    if (pattern == NULL) {
        die("out of memory", NULL);
    }
    fill_full_pattern(pattern);
    pattern[FULL_PAYLOAD] = 0;
    uint32_t crc = imgc_crc32(pattern, FULL_PAYLOAD);
    assert(crc == manifest_hex("full_size_crc32"));

    imgc_view_t v;
    uint8_t *legacy = exact_copy(pattern, FULL_PAYLOAD);
    assert(imgc_parse(legacy, FULL_PAYLOAD, PANEL_W, PANEL_H, &v) ==
           IMGC_LEGACY_OK);
    assert(v.legacy && v.payload_len == FULL_PAYLOAD && v.palette_id == 1);
    free(legacy);

    uint8_t *short_body = exact_copy(pattern, FULL_PAYLOAD - 1);
    assert(imgc_parse(short_body, FULL_PAYLOAD - 1, PANEL_W, PANEL_H, &v) ==
           IMGC_ERR_MAGIC);
    assert(view_is_zero(&v));
    free(short_body);
    uint8_t *long_body = exact_copy(pattern, FULL_PAYLOAD + 1);
    assert(imgc_parse(long_body, FULL_PAYLOAD + 1, PANEL_W, PANEL_H, &v) ==
           IMGC_ERR_MAGIC);
    assert(view_is_zero(&v));
    free(long_body);

    /* A body that starts with the magic is never the legacy form. */
    uint8_t *spim = exact_copy(pattern, FULL_PAYLOAD);
    memcpy(spim, "SPIM", 4);
    imgc_status_t st = imgc_parse(spim, FULL_PAYLOAD, PANEL_W, PANEL_H, &v);
    assert(st != IMGC_LEGACY_OK && st != IMGC_OK);
    assert(view_is_zero(&v));
    free(spim);

    uint8_t *container = malloc(HEADER + FULL_PAYLOAD);
    if (container == NULL) {
        die("out of memory", NULL);
    }
    write_header(container, FULL_PAYLOAD, crc);
    memcpy(container + HEADER, pattern, FULL_PAYLOAD);
    uint8_t *exact = exact_copy(container, HEADER + FULL_PAYLOAD);
    assert(imgc_parse(exact, HEADER + FULL_PAYLOAD, PANEL_W, PANEL_H, &v) ==
           IMGC_OK);
    assert(!v.legacy && v.payload == exact + HEADER &&
           v.payload_len == FULL_PAYLOAD);
    free(exact);
    free(container);
    free(pattern);
}

static uint32_t ref_crc32(const uint8_t *data, size_t len)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int bit = 0; bit < 8; bit++) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return crc ^ 0xFFFFFFFFu;
}

static void table_crc_matches_bitwise_reference(void)
{
    const uint8_t digits[] = "123456789";
    assert(imgc_crc32(digits, 9) == 0xCBF43926u);
    assert(ref_crc32(digits, 9) == 0xCBF43926u);

    uint8_t *body = malloc(FULL_PAYLOAD);
    if (body == NULL) {
        die("out of memory", NULL);
    }
    uint32_t x = 0x12345678u;
    for (size_t i = 0; i < FULL_PAYLOAD; i++) {
        x = x * 1664525u + 1013904223u;
        body[i] = (uint8_t)(x >> 24);
    }
    assert(imgc_crc32(body, FULL_PAYLOAD) == ref_crc32(body, FULL_PAYLOAD));
    assert(imgc_crc32(body, 1) == ref_crc32(body, 1));
    assert(imgc_crc32(body + 1, FULL_PAYLOAD - 1) ==
           ref_crc32(body + 1, FULL_PAYLOAD - 1));
    free(body);
}

static void larger_header_len_values_parse(void)
{
    static const size_t header_lens[] = {24, 255};
    uint8_t *pattern = malloc(FULL_PAYLOAD);
    if (pattern == NULL) {
        die("out of memory", NULL);
    }
    fill_full_pattern(pattern);
    uint32_t crc = imgc_crc32(pattern, FULL_PAYLOAD);
    for (size_t k = 0; k < 2; k++) {
        size_t hl = header_lens[k];
        uint8_t *framed = calloc(hl + FULL_PAYLOAD, 1);
        if (framed == NULL) {
            die("out of memory", NULL);
        }
        write_header(framed, FULL_PAYLOAD, crc);
        framed[5] = (uint8_t)hl;
        memcpy(framed + hl, pattern, FULL_PAYLOAD);
        uint8_t *exact = exact_copy(framed, hl + FULL_PAYLOAD);
        imgc_view_t v;
        assert(imgc_parse(exact, hl + FULL_PAYLOAD, PANEL_W, PANEL_H, &v) ==
               IMGC_OK);
        assert(!v.legacy && v.payload == exact + hl &&
               v.payload_len == FULL_PAYLOAD);
        free(exact);
        free(framed);
    }
    free(pattern);
}

static void hostile_headers_never_read_past_the_buffer(void)
{
    imgc_view_t v;
    uint8_t good[HEADER + 4];
    memset(good, 0, sizeof good);

    /* payload_len 0xFFFFFFFF must be rejected, not wrapped around. */
    write_header(good, 0xFFFFFFFFu, 0);
    uint8_t *b = exact_copy(good, HEADER + 4);
    assert(imgc_parse(b, HEADER + 4, PANEL_W, PANEL_H, &v) == IMGC_ERR_LENGTH);
    assert(view_is_zero(&v));
    free(b);

    /* header_len beyond the buffer. */
    write_header(good, 4, 0);
    good[5] = 255;
    b = exact_copy(good, HEADER + 4);
    assert(imgc_parse(b, HEADER + 4, PANEL_W, PANEL_H, &v) ==
           IMGC_ERR_HEADER_LEN);
    assert(view_is_zero(&v));
    free(b);

    /* header_len 255 on a body that is just the fixed header. */
    b = exact_copy(good, HEADER);
    assert(imgc_parse(b, HEADER, PANEL_W, PANEL_H, &v) == IMGC_ERR_HEADER_LEN);
    free(b);

    /* header_len below the fixed size. */
    write_header(good, 4, 0);
    good[5] = 23;
    b = exact_copy(good, HEADER + 4);
    assert(imgc_parse(b, HEADER + 4, PANEL_W, PANEL_H, &v) ==
           IMGC_ERR_HEADER_LEN);
    free(b);
}

static void every_prefix_of_a_valid_fixture_is_rejected_safely(void)
{
    size_t len;
    uint8_t *full = read_file("valid_v1_8x4.bin", &len);
    for (size_t n = 0; n < len; n++) {
        uint8_t *prefix = exact_copy(full, n);
        imgc_view_t v;
        imgc_status_t st = imgc_parse(prefix, n, 8, 4, &v);
        assert(st != IMGC_OK && st != IMGC_ERR_ARG);
        if (st != IMGC_LEGACY_OK) {
            assert(view_is_zero(&v));
        }
        free(prefix);
    }
    imgc_view_t v;
    assert(imgc_parse(full, len, 8, 4, &v) == IMGC_OK);
    free(full);
}

static void odd_pixel_count_pads_one_nibble(void)
{
    uint8_t payload[11];
    for (size_t i = 0; i < sizeof payload; i++) {
        payload[i] = (uint8_t)(0x12 + i);
    }
    imgc_view_t v;
    uint8_t *legacy = exact_copy(payload, sizeof payload);
    assert(imgc_parse(legacy, sizeof payload, 7, 3, &v) == IMGC_LEGACY_OK);
    assert(v.payload_len == 11);
    free(legacy);

    uint8_t framed[HEADER + 11];
    write_header(framed, 11, imgc_crc32(payload, sizeof payload));
    framed[8] = 7;
    framed[9] = 0;
    framed[10] = 3;
    framed[11] = 0;
    memcpy(framed + HEADER, payload, sizeof payload);
    uint8_t *b = exact_copy(framed, sizeof framed);
    assert(imgc_parse(b, sizeof framed, 7, 3, &v) == IMGC_OK);
    assert(v.payload_len == 11);
    free(b);
}

static uint8_t *v2_view_of(const char *name, size_t *len, imgc_view_t *v)
{
    uint8_t *body = read_file(name, len);
    assert(imgc_parse(body, *len, 8, 4, v) == IMGC_V2_BODY);
    return body;
}

static void v2_output_is_never_written_past_payload_len(void)
{
    static const char *const names[] = {
        "valid_v2_8x4.bin", "bad_v2_truncated_stream.bin",
        "bad_v2_output_short.bin", "bad_v2_output_long.bin",
        "bad_v2_crc.bin"};
    for (size_t i = 0; i < sizeof names / sizeof names[0]; i++) {
        size_t len;
        imgc_view_t v;
        uint8_t *body = v2_view_of(names[i], &len, &v);
        uint8_t buf[16 + 32];
        memset(buf, 0xA5, sizeof buf);
        imgc_status_t st = imgc_decode(&v, buf, v.payload_len, zlib_inflate,
                                       NULL);
        assert((st == IMGC_OK) == (i == 0));
        for (size_t k = v.payload_len; k < sizeof buf; k++) {
            assert(buf[k] == 0xA5);
        }
        free(body);
    }
}

static void v2_decode_rejects_bad_calls_and_hostile_routines(void)
{
    size_t len;
    imgc_view_t v;
    uint8_t *body = v2_view_of("valid_v2_8x4.bin", &len, &v);
    uint8_t buf[17];
    assert(imgc_decode(&v, buf, v.payload_len - 1, zlib_inflate, NULL) ==
           IMGC_ERR_ARG);
    assert(imgc_decode(&v, buf, v.payload_len + 1, zlib_inflate, NULL) ==
           IMGC_ERR_ARG);
    assert(imgc_decode(&v, NULL, v.payload_len, zlib_inflate, NULL) ==
           IMGC_ERR_ARG);
    assert(imgc_decode(&v, buf, v.payload_len, NULL, NULL) == IMGC_ERR_ARG);
    assert(imgc_decode(NULL, buf, v.payload_len, zlib_inflate, NULL) ==
           IMGC_ERR_ARG);
    assert(imgc_decode(&v, buf, v.payload_len, overclaiming_inflate, NULL) ==
           IMGC_ERR_INFLATE);
    imgc_view_t legacy_like = v;
    legacy_like.stream = NULL;
    assert(imgc_decode(&legacy_like, buf, v.payload_len, zlib_inflate, NULL) ==
           IMGC_ERR_ARG);
    free(body);
}

static void v2_compressed_len_above_the_cap_is_rejected_at_parse(void)
{
    size_t len;
    imgc_view_t v;
    uint8_t *body = v2_view_of("valid_v2_8x4.bin", &len, &v);
    /* compressed_len 524289 with a body of exactly that stream length. */
    size_t big = 524289u;
    uint8_t *huge = calloc(28 + big, 1);
    if (huge == NULL) {
        die("out of memory", NULL);
    }
    memcpy(huge, body, 28);
    put32(huge + 24, (uint32_t)big);
    uint8_t *exact = exact_copy(huge, 28 + big);
    assert(imgc_parse(exact, 28 + big, 8, 4, &v) == IMGC_ERR_LENGTH);
    assert(view_is_zero(&v));
    /* compressed_len 0xFFFFFFFF must not wrap either. */
    put32(body + 24, 0xFFFFFFFFu);
    assert(imgc_parse(body, len, 8, 4, &v) == IMGC_ERR_LENGTH);
    free(exact);
    free(huge);
    free(body);
}

static void v2_header_rules(void)
{
    size_t len;
    imgc_view_t v;
    uint8_t *body = v2_view_of("valid_v2_8x4.bin", &len, &v);
    body[6] = 0; /* flag bit 0 clear in a v2 header */
    assert(imgc_parse(body, len, 8, 4, &v) == IMGC_ERR_FLAGS);
    body[6] = 3; /* unknown extra flag bit */
    assert(imgc_parse(body, len, 8, 4, &v) == IMGC_ERR_FLAGS);
    body[6] = 1;
    body[5] = 24; /* v2 with the v1 header length */
    assert(imgc_parse(body, len, 8, 4, &v) == IMGC_ERR_HEADER_LEN);
    body[5] = 28;
    body[4] = 3; /* unknown version */
    assert(imgc_parse(body, len, 8, 4, &v) == IMGC_ERR_VERSION);
    body[4] = 1; /* v1 header carrying the compression flag */
    assert(imgc_parse(body, len, 8, 4, &v) == IMGC_ERR_FLAGS);
    free(body);
    for (size_t n = 0; n < 28; n++) { /* v2 cut inside the header */
        body = read_file("valid_v2_8x4.bin", &len);
        assert(imgc_parse(body, n, 8, 4, &v) != IMGC_V2_BODY);
        free(body);
    }
}

static void argument_errors(void)
{
    imgc_view_t v;
    uint8_t one = 0;
    assert(imgc_parse(&one, 1, 8, 4, NULL) == IMGC_ERR_ARG);
    assert(imgc_parse(&one, 1, 0, 4, &v) == IMGC_ERR_ARG);
    assert(view_is_zero(&v));
    assert(imgc_parse(&one, 1, 8, 0, &v) == IMGC_ERR_ARG);
    assert(imgc_parse(NULL, 1, 8, 4, &v) == IMGC_ERR_ARG);
    assert(imgc_parse(NULL, 0, 8, 4, &v) == IMGC_ERR_TRUNCATED);
    assert(view_is_zero(&v));
}

int main(void)
{
    fixture_dir = getenv("FIXTURE_DIR");
    if (fixture_dir == NULL || fixture_dir[0] == '\0') {
        die("FIXTURE_DIR is not set", NULL);
    }
    manifest_cases_match_the_declared_class();
    crc32_matches_the_standard_check_value();
    full_size_legacy_and_container();
    table_crc_matches_bitwise_reference();
    larger_header_len_values_parse();
    hostile_headers_never_read_past_the_buffer();
    every_prefix_of_a_valid_fixture_is_rejected_safely();
    odd_pixel_count_pads_one_nibble();
    argument_errors();
    v2_output_is_never_written_past_payload_len();
    v2_decode_rejects_bad_calls_and_hostile_routines();
    v2_compressed_len_above_the_cap_is_rejected_at_parse();
    v2_header_rules();
    printf("test_image_container: all passed\n");
    return 0;
}
