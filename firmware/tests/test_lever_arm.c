/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the shared day switch.
 *
 * tests/fixtures/lever_arm/arm-cases.txt is shared with the analysis tool
 * (hardware/wakeclaim_arms.py), so the frame and the analysis agree on which
 * UTC days are ON. FIXTURE_DIR names the sibling image_container directory
 * (run_host_tests.sh exports it); the cases file is found next to it. The test
 * exits non-zero if FIXTURE_DIR is unset, the file cannot be read, holds no
 * case, or holds a malformed line.
 *
 *   cc main/lever_arm.c tests/test_lever_arm.c -o /tmp/tl && \
 *      FIXTURE_DIR=tests/fixtures/image_container /tmp/tl
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../main/lever_arm.h"

static int failures;

static void die(const char *msg, const char *detail)
{
    fprintf(stderr, "test_lever_arm: %s%s%s\n", msg,
            detail != NULL ? ": " : "", detail != NULL ? detail : "");
    exit(1);
}

static void check(bool ok, const char *what, long long t)
{
    if (!ok) {
        fprintf(stderr, "test_lever_arm: FAIL %s (time %lld)\n", what, t);
        failures++;
    }
}

/* Parses "<unix time> <ON|OFF> [# comment]"; false on a malformed line. */
static bool parse_case(const char *line, long long *t, bool *on)
{
    char word[16];
    char rest[256];
    int n = sscanf(line, "%lld %15s %255[^\n]", t, word, rest);
    if (n < 2) {
        return false;
    }
    if (n == 3 && rest[0] != '#') {
        return false;
    }
    if (strcmp(word, "ON") == 0) {
        *on = true;
        return true;
    }
    if (strcmp(word, "OFF") == 0) {
        *on = false;
        return true;
    }
    return false;
}

static void run_cases_file(void)
{
    const char *dir = getenv("FIXTURE_DIR");
    if (dir == NULL || dir[0] == '\0') {
        die("FIXTURE_DIR is not set", NULL);
    }
    char path[1024];
    if (snprintf(path, sizeof path, "%s/../lever_arm/arm-cases.txt", dir) >=
        (int)sizeof path) {
        die("cases path too long", dir);
    }
    FILE *f = fopen(path, "r");
    if (f == NULL) {
        die("cannot open cases file", path);
    }
    char line[512];
    int lineno = 0;
    int cases = 0;
    while (fgets(line, sizeof line, f) != NULL) {
        lineno++;
        const char *p = line;
        while (*p == ' ' || *p == '\t') {
            p++;
        }
        if (*p == '#' || *p == '\n' || *p == '\0') {
            continue;
        }
        long long t;
        bool on;
        if (!parse_case(p, &t, &on)) {
            char where[32];
            snprintf(where, sizeof where, "line %d", lineno);
            fclose(f);
            die("malformed case", where);
        }
        cases++;
        check(fp_lever_arm_acts(FP_LEVER_ARM_INTERLEAVED, t) == on,
              on ? "interleaved should act" : "interleaved should not act", t);
        check(fp_lever_arm_acts(FP_LEVER_ARM_ALWAYS, t), "always acts", t);
    }
    fclose(f);
    if (cases == 0) {
        die("cases file holds no case", path);
    }
}

int main(void)
{
    run_cases_file();

    /* An unset or negative clock never picks the ON arm when interleaved,
     * and never blocks the levers when always. */
    check(!fp_lever_arm_acts(FP_LEVER_ARM_INTERLEAVED, 0), "time 0 off", 0);
    check(!fp_lever_arm_acts(FP_LEVER_ARM_INTERLEAVED, -86400),
          "negative time off", -86400);
    check(!fp_lever_arm_acts(FP_LEVER_ARM_INTERLEAVED, INT64_MIN),
          "min time off", 0);
    check(fp_lever_arm_acts(FP_LEVER_ARM_ALWAYS, 0), "always, time 0", 0);
    check(fp_lever_arm_acts(FP_LEVER_ARM_ALWAYS, -1), "always, negative", -1);

    /* The far future stays well defined: day 30000 is even, 30001 odd. */
    check(!fp_lever_arm_acts(FP_LEVER_ARM_INTERLEAVED, 30000LL * 86400),
          "far even day off", 30000LL * 86400);
    check(fp_lever_arm_acts(FP_LEVER_ARM_INTERLEAVED, 30001LL * 86400),
          "far odd day on", 30001LL * 86400);

    if (failures != 0) {
        fprintf(stderr, "test_lever_arm: %d failure(s)\n", failures);
        return 1;
    }
    printf("test_lever_arm: ok\n");
    return 0;
}
