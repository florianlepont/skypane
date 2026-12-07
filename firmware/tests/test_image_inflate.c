/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* HOST_TEST_DEPS: image_container.c */
/* HOST_TEST_LIBS: -lz */
/* Host-side unit test for the fail-closed decode sequence of the compressed
 * image container: every allocation, the inflate, the exact length, the CRC
 * and every free are driven through injected operations, including failing
 * ones. The fixtures are the golden files shared with the container reader
 * (FIXTURE_DIR, exported by run_host_tests.sh).
 *
 *   cc -fsanitize=address,undefined main/image_inflate.c \
 *      main/image_container.c tests/test_image_inflate.c -lz -o /tmp/tii && \
 *      FIXTURE_DIR=tests/fixtures/image_container /tmp/tii
 */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <zlib.h>

#include "../main/image_container.h"
#include "../main/image_inflate.h"

#define PANEL_W 8u
#define PANEL_H 4u
#define PAYLOAD 16u
#define HEADER 24u

/* What the fake operations saw and what they are told to do. */
typedef struct {
    int out_allocs, out_frees, state_allocs, state_frees, inflate_calls;
    int fail_out_alloc, fail_state_alloc;
    int mode; /* 0 zlib, 1 fixed byte count, 2 failure, 3 wrong state */
    int64_t fixed_count;
    void *state;
    uint8_t *out;
} fake_t;

static fake_t fake;

static void fake_reset(void)
{
    memset(&fake, 0, sizeof fake);
}

static uint8_t *fake_alloc_out(size_t len)
{
    fake.out_allocs++;
    if (fake.fail_out_alloc) {
        return NULL;
    }
    fake.out = malloc(len);
    assert(fake.out != NULL);
    memset(fake.out, 0xA5, len);
    return fake.out;
}

static void fake_free_out(uint8_t *p)
{
    assert(p == fake.out && p != NULL);
    fake.out_frees++;
    free(p);
}

static void *fake_alloc_state(void)
{
    fake.state_allocs++;
    if (fake.fail_state_alloc) {
        return NULL;
    }
    fake.state = malloc(64);
    assert(fake.state != NULL);
    return fake.state;
}

static void fake_free_state(void *p)
{
    assert(p == fake.state && p != NULL);
    fake.state_frees++;
    free(p);
}

static int64_t zlib_raw_inflate(uint8_t *out, size_t out_len,
                                const uint8_t *in, size_t in_len)
{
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

static int64_t fake_inflate(void *ctx, uint8_t *out, size_t out_len,
                            const uint8_t *in, size_t in_len)
{
    fake.inflate_calls++;
    assert(ctx == fake.state); /* the state the sequence allocated */
    if (fake.mode == 1) {
        memset(out, 0, out_len);
        return fake.fixed_count;
    }
    if (fake.mode == 2) {
        return -1;
    }
    return zlib_raw_inflate(out, out_len, in, in_len);
}

static const fp_v2_ops_t ops = {
    fake_alloc_out, fake_free_out, fake_alloc_state, fake_free_state,
    fake_inflate,
};

static const char *fixture_dir;

static void die(const char *msg, const char *detail)
{
    fprintf(stderr, "test_image_inflate: %s: %s\n", msg, detail);
    exit(1);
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
    uint8_t *buf = malloc(4096);
    if (buf == NULL) {
        die("out of memory", name);
    }
    size_t n = fread(buf, 1, 4096, f);
    fclose(f);
    *len_out = n;
    return buf;
}

/* Parses a v2 fixture to its framed view; the body stays owned by the caller. */
static imgc_view_t parse_v2(uint8_t *body, size_t len)
{
    imgc_view_t view;
    assert(imgc_parse(body, len, PANEL_W, PANEL_H, &view) == IMGC_V2_BODY);
    assert(view.payload == NULL && view.payload_len == PAYLOAD);
    return view;
}

static void assert_nothing_leaks(void)
{
    assert(fake.out_allocs - (fake.fail_out_alloc ? 1 : 0) == fake.out_frees);
    assert(fake.state_allocs - (fake.fail_state_alloc ? 1 : 0) ==
           fake.state_frees);
}

static void success_equals_the_v1_payload(void)
{
    size_t len, v1_len;
    uint8_t *body = read_file("valid_v2_8x4.bin", &len);
    uint8_t *v1 = read_file("valid_v1_8x4.bin", &v1_len);
    imgc_view_t view = parse_v2(body, len);
    uint8_t *out = NULL;
    fake_reset();
    assert(fp_v2_decode_run(&ops, &view, PAYLOAD, &out) == FP_V2_OK);
    assert(out == fake.out && out != NULL);
    assert(memcmp(out, v1 + HEADER, PAYLOAD) == 0);
    /* The decompressor state is gone; only the output is handed back. */
    assert(fake.out_allocs == 1 && fake.out_frees == 0);
    assert(fake.state_allocs == 1 && fake.state_frees == 1);
    assert(fake.inflate_calls == 1);
    ops.free_out(out);
    free(body);
    free(v1);
}

static void failed_output_allocation_never_inflates(void)
{
    size_t len;
    uint8_t *body = read_file("valid_v2_8x4.bin", &len);
    imgc_view_t view = parse_v2(body, len);
    uint8_t *out = (uint8_t *)(uintptr_t)1;
    fake_reset();
    fake.fail_out_alloc = 1;
    assert(fp_v2_decode_run(&ops, &view, PAYLOAD, &out) == FP_V2_ERR_ALLOC_OUT);
    assert(out == NULL);
    assert(fake.inflate_calls == 0);
    assert(fake.state_allocs == 0 && fake.out_frees == 0);
    assert_nothing_leaks();
    free(body);
}

static void failed_state_allocation_frees_the_output(void)
{
    size_t len;
    uint8_t *body = read_file("valid_v2_8x4.bin", &len);
    imgc_view_t view = parse_v2(body, len);
    uint8_t *out = (uint8_t *)(uintptr_t)1;
    fake_reset();
    fake.fail_state_alloc = 1;
    assert(fp_v2_decode_run(&ops, &view, PAYLOAD, &out) ==
           FP_V2_ERR_ALLOC_STATE);
    assert(out == NULL);
    assert(fake.inflate_calls == 0);
    assert(fake.out_allocs == 1 && fake.out_frees == 1);
    assert(fake.state_frees == 0);
    assert_nothing_leaks();
    free(body);
}

static void wrong_byte_counts_and_failures_are_rejected(void)
{
    size_t len;
    uint8_t *body = read_file("valid_v2_8x4.bin", &len);
    imgc_view_t view = parse_v2(body, len);
    const int64_t counts[] = {-1, 0, PAYLOAD - 1, PAYLOAD + 1,
                              (int64_t)PAYLOAD * 1000};
    for (size_t i = 0; i < sizeof counts / sizeof counts[0]; i++) {
        uint8_t *out = (uint8_t *)(uintptr_t)1;
        fake_reset();
        fake.mode = 1;
        fake.fixed_count = counts[i];
        assert(fp_v2_decode_run(&ops, &view, PAYLOAD, &out) ==
               FP_V2_ERR_INFLATE);
        assert(out == NULL);
        assert(fake.out_frees == 1 && fake.state_frees == 1);
        assert_nothing_leaks();
    }
    uint8_t *out = (uint8_t *)(uintptr_t)1;
    fake_reset();
    fake.mode = 2; /* the routine reports a failure status */
    assert(fp_v2_decode_run(&ops, &view, PAYLOAD, &out) == FP_V2_ERR_INFLATE);
    assert(out == NULL);
    assert(fake.out_frees == 1 && fake.state_frees == 1);
    assert_nothing_leaks();
    free(body);
}

static void bad_fixtures_fail_closed(void)
{
    static const struct {
        const char *file;
        fp_v2_status_t expected;
    } cases[] = {
        {"bad_v2_crc.bin", FP_V2_ERR_CRC},
        {"bad_v2_output_short.bin", FP_V2_ERR_INFLATE},
        {"bad_v2_output_long.bin", FP_V2_ERR_INFLATE},
        {"bad_v2_truncated_stream.bin", FP_V2_ERR_INFLATE},
    };
    for (size_t i = 0; i < sizeof cases / sizeof cases[0]; i++) {
        size_t len;
        uint8_t *body = read_file(cases[i].file, &len);
        imgc_view_t view = parse_v2(body, len);
        uint8_t *out = (uint8_t *)(uintptr_t)1;
        fake_reset();
        if (fp_v2_decode_run(&ops, &view, PAYLOAD, &out) != cases[i].expected) {
            fprintf(stderr, "%s: wrong status\n", cases[i].file);
            abort();
        }
        assert(out == NULL);
        assert(fake.out_allocs == 1 && fake.out_frees == 1);
        assert(fake.state_allocs == 1 && fake.state_frees == 1);
        assert_nothing_leaks();
        free(body);
    }
}

static void bad_arguments_allocate_nothing(void)
{
    size_t len;
    uint8_t *body = read_file("valid_v2_8x4.bin", &len);
    imgc_view_t view = parse_v2(body, len);
    uint8_t *out;
    fake_reset();
    /* The caller's panel size must equal the container's payload length. */
    out = (uint8_t *)(uintptr_t)1;
    assert(fp_v2_decode_run(&ops, &view, PAYLOAD + 1, &out) == FP_V2_ERR_ARG);
    assert(out == NULL);
    assert(fp_v2_decode_run(&ops, &view, 0, &out) == FP_V2_ERR_ARG);
    assert(fp_v2_decode_run(NULL, &view, PAYLOAD, &out) == FP_V2_ERR_ARG);
    assert(fp_v2_decode_run(&ops, NULL, PAYLOAD, &out) == FP_V2_ERR_ARG);
    assert(fp_v2_decode_run(&ops, &view, PAYLOAD, NULL) == FP_V2_ERR_ARG);
    /* A view that is not a framed v2 body (a decoded v1 view) is refused. */
    imgc_view_t not_v2 = view;
    not_v2.stream = NULL;
    assert(fp_v2_decode_run(&ops, &not_v2, PAYLOAD, &out) == FP_V2_ERR_ARG);
    imgc_view_t legacy = view;
    legacy.legacy = true;
    assert(fp_v2_decode_run(&ops, &legacy, PAYLOAD, &out) == FP_V2_ERR_ARG);
    {
        fp_v2_ops_t broken = ops;
        broken.inflate = NULL;
        assert(fp_v2_decode_run(&broken, &view, PAYLOAD, &out) ==
               FP_V2_ERR_ARG);
        broken = ops;
        broken.free_state = NULL;
        assert(fp_v2_decode_run(&broken, &view, PAYLOAD, &out) ==
               FP_V2_ERR_ARG);
    }
    assert(fake.out_allocs == 0 && fake.state_allocs == 0);
    assert(fake.inflate_calls == 0);
    free(body);
}

int main(void)
{
    fixture_dir = getenv("FIXTURE_DIR");
    if (fixture_dir == NULL || fixture_dir[0] == '\0') {
        die("FIXTURE_DIR is not set", "run via run_host_tests.sh");
    }
    success_equals_the_v1_payload();
    failed_output_allocation_never_inflates();
    failed_state_allocation_frees_the_output();
    wrong_byte_counts_and_failures_are_rejected();
    bad_fixtures_fail_closed();
    bad_arguments_allocate_nothing();
    printf("image_inflate: all cases pass\n");
    return 0;
}
