/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The first-start self-test: when it runs and the exact lines it prints on
 * the USB console. Pure C, no ESP-IDF, host-compilable.
 *
 * Gate. The self-test runs only on the first start of a prepared frame: the
 * boot counter is 1, the preparation page asked for it and no earlier run
 * left its record. The first stage (fp_selftest_first_start) looks at the
 * boot counter alone, so a caller reads no flash and starts no radio on any
 * other wake.
 *
 * Grammar. A block is five lines, each ending with one newline:
 *
 *   SKYPANE-SELFTEST v1 start
 *   SKYPANE-SELFTEST v1 wifi ok n=12 best=-48
 *   SKYPANE-SELFTEST v1 wifi fail n=0
 *   SKYPANE-SELFTEST v1 battery ok mv=4098
 *   SKYPANE-SELFTEST v1 battery fail mv=3012
 *   SKYPANE-SELFTEST v1 display ok
 *   SKYPANE-SELFTEST v1 display fail why=timeout      (or init, or busy)
 *   SKYPANE-SELFTEST v1 end
 *
 * Closed alphabet. Every line is built from integers and the fixed words
 * above. No function here takes a string from outside, so a network name, a
 * password or a pairing code has no path to the console; the output holds
 * only letters, digits, space, '=', '-' and newline.
 *
 * Clamps and units. n is the number of networks seen, clamped to 0..999.
 * best is the strongest signal in dBm, clamped to -127..-1, and is left out
 * when no network was seen. mv is the mean battery voltage in millivolts,
 * clamped to 0..99999; 0 means unknown. A buffer too small for a line, or a
 * display code outside the three failure reasons, yields an empty string and
 * a return of 0, never half a line or a free-text word.
 *
 * Display. The check has two outcomes on both boards: ok, or fail with one
 * reason word. The verdict is one function shared by the two board sets; the
 * sets differ only in their numbers.
 *
 * The lines in tests/fixtures/selftest_lines.txt are the same lines the page
 * parser is tested on. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Prefix of every line. */
#define FP_SELFTEST_PREFIX "SKYPANE-SELFTEST v1"

/* Room for one line and for a whole block, terminator included. */
#define FP_SELFTEST_LINE_MAX 64
#define FP_SELFTEST_BLOCK_MAX 256

/* ------------------------------------------------------------ board sets
 *
 * Each board has one set of numbers. The build selects the set the same way
 * the panel driver is selected (fp_selftest_board). Millivolts are pack
 * voltage after the board's divider; milliseconds are wall time.
 *
 * Second board (Seeed XIAO ePaper EE04, 7.3-inch panel). Measured on a bench
 * with the frame on USB, 20 readings per boot:
 *  - with a cell connected the mean was 4101 to 4188 mV and the spread of
 *    the 20 readings at most 254 mV (12 boots on each of two boards);
 *  - with no cell, the input floating, the mean was 3868 to 3899 mV and the
 *    spread at least 1176 mV (13 boots).
 *  The range 3300 to 4350 mV brackets a lithium cell from near empty to full
 *  charge; the spread limit of 400 mV sits between 254 and 1176. A partly
 *  discharged cell was not measured, so the verdict says the voltage looks
 *  plausible, not that a battery was detected. The 7.3-inch init waits on
 *  the busy line itself and returned in 244 ms on every boot with the panel
 *  connected; with the flex unplugged it never returned, so the check waits
 *  at most 3000 ms.
 *
 * EE02 (13.3-inch panel): NOT MEASURED. Every EE02 number below is an
 * unmeasured default, verified by host tests only. The range is copied from
 * the second board; the spread limit is zero, which means the verdict looks
 * at the range alone; the sample minimum and the timeout are the second
 * board's. On this board the init writes its register sequence over a
 * write-only bus and never waits on the busy line, so the panel's power-on
 * and power-off waits (the contact probe of the 13.3-inch driver) are what
 * make the panel answer on that line.
 */

/* Busy line level when the panel is idle: high on both panels (low means
 * busy). */
#define FP_SELFTEST_BUSY_IDLE_LEVEL 1

/* Shared by both boards. How the console is kept readable: the block is
 * printed again every FP_SELFTEST_REPEAT_INTERVAL_MS for
 * FP_SELFTEST_LINGER_MS, so a reader that opens the port late (the USB
 * console is lost for about the first half second of every boot and again
 * at every re-enumeration) still catches a whole block. Design values, not
 * measurements: a block is about 160 bytes, a repeat every two seconds costs
 * a few hundred microseconds of printing (the longest print call measured
 * was 550 us), and twelve seconds covers the 4.3 s the first complete block
 * took to arrive on the second board plus a reader that opens late. */
#define FP_SELFTEST_REPEAT_INTERVAL_MS 2000
#define FP_SELFTEST_LINGER_MS 12000

/* Second board. Measured basis in the block above. */
#define FP_SELFTEST_SECOND_BATTERY_MIN_MV 3300      /* mV, mean at or above */
#define FP_SELFTEST_SECOND_BATTERY_MAX_MV 4350      /* mV, mean at or below */
#define FP_SELFTEST_SECOND_SPREAD_LIMIT_MV 400      /* mV, max minus min */
#define FP_SELFTEST_SECOND_MIN_SAMPLES 20           /* readings per check */
#define FP_SELFTEST_SECOND_DISPLAY_TIMEOUT_MS 3000  /* ms: the init, which waits on the busy line */

/* EE02. Unmeasured defaults, host-tested only: see the block above. */
#define FP_SELFTEST_EE02_BATTERY_MIN_MV 3300        /* mV, unmeasured default */
#define FP_SELFTEST_EE02_BATTERY_MAX_MV 4350        /* mV, unmeasured default */
#define FP_SELFTEST_EE02_SPREAD_LIMIT_MV 0          /* 0: range only, unmeasured default */
#define FP_SELFTEST_EE02_MIN_SAMPLES 20             /* readings, unmeasured default */
#define FP_SELFTEST_EE02_DISPLAY_TIMEOUT_MS 3000    /* ms: init plus contact probe, unmeasured default */

typedef struct {
    int battery_min_mv;          /* mean at or above this passes */
    int battery_max_mv;          /* mean at or below this passes */
    int battery_spread_limit_mv; /* spread at or below this passes; 0 = ignored */
    int battery_min_samples;     /* fewer readings than this is unknown */
    int display_timeout_ms;      /* contact taking this long or more fails */
} fp_selftest_board_t;

extern const fp_selftest_board_t FP_SELFTEST_BOARD_EE02;
extern const fp_selftest_board_t FP_SELFTEST_BOARD_SECOND;

/* The set of the board this build is for: the second board's when the
 * 7.3-inch panel is configured, the EE02's otherwise. */
const fp_selftest_board_t *fp_selftest_board(void);

/* ---------------------------------------------------------------- gate */

/* First stage: true for a boot counter of 1 only. */
bool fp_selftest_first_start(uint32_t boot_count);

/* Both stages: true only for a boot counter of 1, a request present and no
 * done record. */
bool fp_selftest_should_run(uint32_t boot_count, bool requested, bool done);

/* --------------------------------------------------------------- lines */

/* The outcomes of the display check. Any other value in a result prints
 * nothing. */
typedef enum {
    FP_SELFTEST_DISPLAY_OK = 0,
    FP_SELFTEST_DISPLAY_FAIL_INIT = 1,
    FP_SELFTEST_DISPLAY_FAIL_TIMEOUT = 2,
    FP_SELFTEST_DISPLAY_FAIL_BUSY = 3
} fp_selftest_display_t;

typedef enum {
    FP_SELFTEST_CHECK_START = 0,
    FP_SELFTEST_CHECK_WIFI = 1,
    FP_SELFTEST_CHECK_BATTERY = 2,
    FP_SELFTEST_CHECK_DISPLAY = 3,
    FP_SELFTEST_CHECK_END = 4
} fp_selftest_check_t;

/* What the block reports. The verdict flags and the display code are the
 * outcome of the checks; the numbers are what the lines print. */
typedef struct {
    int wifi_ok;
    int wifi_n;          /* networks seen */
    int wifi_best_dbm;   /* strongest signal */
    int battery_ok;
    int battery_mv;      /* mean voltage, 0 = unknown */
    int display;         /* an fp_selftest_display_t value */
} fp_selftest_result_t;

/* ------------------------------------------------------------- verdicts
 *
 * Every verdict takes integers only; the code that reads the hardware lives
 * elsewhere and feeds these. */

/* Wi-Fi: ok when at least one network was seen. The strongest signal does
 * not change the verdict. */
bool fp_selftest_wifi_verdict(int network_count, int best_dbm);

/* Battery: the mean is in the board's range and, when the board has a spread
 * limit above zero, the spread is within it. A mean of zero or less is
 * unknown and never passes. */
bool fp_selftest_battery_ok(const fp_selftest_board_t *board, int mean_mv,
                            int spread_mv);

/* Battery from raw readings in millivolts: the mean (rounded to nearest) and
 * the spread (largest minus smallest) go to mean_mv and spread_mv (either may
 * be NULL). Fewer readings than the board's minimum, no readings, or any
 * reading of zero or less is unknown: both outputs are 0 and the result is
 * false. */
bool fp_selftest_battery_verdict(const fp_selftest_board_t *board,
                                 const int *samples_mv, size_t count,
                                 int *mean_mv, int *spread_mv);

/* Display: the same function and the same outcomes on both boards. In this
 * fixed order: a contact error is fail why=init; an elapsed time of the
 * board's timeout or more (or an elapsed time below zero, which cannot have
 * happened) is fail why=timeout; a busy line that does not read idle is fail
 * why=busy; otherwise ok. contact_err is 0 when the panel contact succeeded;
 * busy_idle is nonzero when the busy line reads its idle level; elapsed_ms
 * is the whole panel contact. */
fp_selftest_display_t fp_selftest_display_verdict(
    const fp_selftest_board_t *board, int contact_err, int busy_idle,
    int elapsed_ms);

/* The raw readings of one run. */
typedef struct {
    int wifi_n;
    int wifi_best_dbm;
    int battery_mean_mv;
    int battery_spread_mv;
    int display_err;
    int display_busy_idle;
    int display_ms;
} fp_selftest_input_t;

/* All three verdicts for one board's set, ready for fp_selftest_block. With
 * no board or no input every check fails (display: why=init). */
fp_selftest_result_t fp_selftest_evaluate(const fp_selftest_board_t *board,
                                          const fp_selftest_input_t *in);

/* Writes one line (newline included) for one check into out (cap bytes
 * including the terminator) and returns its length. Returns 0 and leaves an
 * empty string when the line does not fit or the result cannot be printed
 * (no result for a check that needs one, a display code outside the four
 * outcomes). The start and end lines ignore r, which may be NULL. */
size_t fp_selftest_line(char *out, size_t cap, fp_selftest_check_t which,
                        const fp_selftest_result_t *r);

/* Writes the five lines in order and returns the total length; 0 and an
 * empty string when they do not all fit or any line cannot be printed. */
size_t fp_selftest_block(char *out, size_t cap, const fp_selftest_result_t *r);
