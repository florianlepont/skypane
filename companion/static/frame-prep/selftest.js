/*
 * SkyPane companion - frame-prep/selftest.js.
 *
 * The model of the frame's self-test output: it turns the text a freshly
 * written frame prints on its USB console into records of fixed words and
 * bounded integers. Pure functions, no DOM, no storage, no network, and no
 * clock. It never retains or returns console text.
 *
 * The console is an untrusted channel: whatever is on the cable is bytes a
 * device chose to print. The grammar is closed. A line is understood only
 * when it is exactly one of the lines the firmware prints (a start marker, a
 * line per check, an end marker, all with the version word v1); every other
 * line, however hostile, becomes nothing. Understanding is done by a
 * whitelist of characters first and then by comparing each word with the
 * allowed literal. A value is never built from a word that was not compared,
 * so a record can hold only the fixed words below and integers inside their
 * bounds, and nothing a board prints can reach the page as text.
 *
 * The lines are the ones in firmware/main/selftest_format.h; the same golden
 * fixture is printed by the firmware's host test and parsed by this module's
 * tests.
 */

/** Longest line the splitter keeps; a longer line is dropped whole. */
export const MAX_LINE_CHARS = 200;

// The firmware's longest line is well under this; a longer one is not one of
// its lines.
const MAX_PARSED_CHARS = 64;

// Bounds the firmware clamps its numbers to.
export const MAX_NETWORKS = 999;
export const BEST_DBM_LOWEST = -127;
export const BEST_DBM_HIGHEST = -1;
export const MAX_MILLIVOLTS = 99999;

const PREFIX = "SKYPANE-SELFTEST";
const GRAMMAR_VERSION = "v1";

// Letters, digits, space, equals sign and minus sign: the alphabet of every
// line the firmware prints.
const ALLOWED_CHARACTERS = /^[A-Za-z0-9 =-]*$/;
const VERSION_WORD = /^v[0-9]{1,3}$/;
const COUNT_DIGITS = /^(0|[1-9][0-9]{0,2})$/;
const SIGNAL_DIGITS = /^-[1-9][0-9]{0,2}$/;
const MILLIVOLT_DIGITS = /^(0|[1-9][0-9]{0,4})$/;

/**
 * A splitter that turns decoded chunks into complete lines. Returns a
 * function taking one chunk (anything but a string counts as empty) and
 * returning the array of lines that chunk completed. Carriage returns are
 * dropped, a partial line is held until its newline arrives, and a line
 * longer than MAX_LINE_CHARS is discarded whole, the splitter recovering at
 * the next newline. The held partial line never exceeds the cap.
 */
export function createLineSplitter() {
  let held = "";
  let discarding = false;

  function take(piece) {
    if (discarding) return;
    if (held.length + piece.length > MAX_LINE_CHARS) {
      held = "";
      discarding = true;
      return;
    }
    held += piece;
  }

  return function split(chunk) {
    const lines = [];
    if (typeof chunk !== "string") return lines;
    const pieces = chunk.split("\n");
    pieces.forEach((piece, index) => {
      take(piece.replace(/\r/g, ""));
      if (index === pieces.length - 1) return;
      if (!discarding) lines.push(held);
      held = "";
      discarding = false;
    });
    return lines;
  };
}

/** The integer in `word` when it is `name=` and digits of the given shape. */
function field(word, name, shape) {
  if (!word.startsWith(name + "=")) return null;
  const digits = word.slice(name.length + 1);
  return shape.test(digits) ? Number(digits) : null;
}

/** "ok" or "failed" for the words ok and fail; null for any other word. */
function verdictOf(word) {
  if (word === "ok") return "ok";
  if (word === "fail") return "failed";
  return null;
}

function parseWifi(words) {
  const verdict = verdictOf(words[1]);
  const count = words.length >= 3 ? field(words[2], "n", COUNT_DIGITS) : null;
  if (verdict === null || count === null) return null;
  if (count === 0) {
    if (verdict !== "failed" || words.length !== 3) return null;
    return { kind: "wifi", verdict: "failed", count: 0, best: null };
  }
  const best = words.length === 4 ? field(words[3], "best", SIGNAL_DIGITS) : null;
  if (best === null || best < BEST_DBM_LOWEST || best > BEST_DBM_HIGHEST) return null;
  return { kind: "wifi", verdict, count, best };
}

function parseBattery(words) {
  const verdict = verdictOf(words[1]);
  const millivolts = words.length === 3 ? field(words[2], "mv", MILLIVOLT_DIGITS) : null;
  if (verdict === null || millivolts === null) return null;
  // The firmware never prints ok for an unknown voltage.
  if (verdict === "ok" && millivolts === 0) return null;
  return { kind: "battery", verdict, millivolts };
}

function displayFailure(word) {
  if (word === "why=init") return "init";
  if (word === "why=timeout") return "timeout";
  if (word === "why=busy") return "busy";
  return null;
}

function parseDisplay(words) {
  if (words.length === 2 && words[1] === "ok") {
    return { kind: "display", verdict: "ok", reason: "none" };
  }
  if (words.length !== 3 || words[1] !== "fail") return null;
  const reason = displayFailure(words[2]);
  return reason === null ? null : { kind: "display", verdict: "failed", reason };
}

/** The words after the version word of a version 1 line. */
function parseBody(words) {
  const check = words[0];
  if (check === "start") return words.length === 1 ? { kind: "start", version: GRAMMAR_VERSION } : null;
  if (check === "end") return words.length === 1 ? { kind: "end" } : null;
  if (check === "wifi") return parseWifi(words);
  if (check === "battery") return parseBattery(words);
  if (check === "display") return parseDisplay(words);
  return null;
}

/**
 * One line of console text as a record, or null when the line is not exactly
 * one the firmware prints. Records:
 *   { kind: "start", version: "v1" }
 *   { kind: "end" }
 *   { kind: "wifi", verdict: "ok" | "failed", count, best }  (best is null
 *       when no network was seen)
 *   { kind: "battery", verdict: "ok" | "failed", millivolts }
 *   { kind: "display", verdict: "ok" | "failed", reason }  (reason is "none",
 *       "init", "timeout" or "busy")
 *   { kind: "other_version" }  (a start marker of another version)
 * Never throws and never returns a string that was read from the line.
 */
export function parseLine(line) {
  if (typeof line !== "string" || line.length === 0 || line.length > MAX_PARSED_CHARS) {
    return null;
  }
  if (!ALLOWED_CHARACTERS.test(line)) return null;
  const words = line.split(" ");
  if (words.length < 3 || words[0] !== PREFIX || !VERSION_WORD.test(words[1])) return null;
  const rest = words.slice(2);
  if (words[1] !== GRAMMAR_VERSION) {
    return rest.length === 1 && rest[0] === "start" ? { kind: "other_version" } : null;
  }
  return parseBody(rest);
}

// ---------------------------------------------------------------------------
// The state model. It has no clock: every call that depends on time takes the
// time as an argument, in milliseconds on any one scale, so the page owns the
// clock and a test drives time by hand.

/**
 * How long after the reader opens a frame may stay silent before the page
 * says the release does not report a self-test. On the measured 7.3-inch
 * board the first complete block reached the page 4291 ms after the board
 * restarted (the board scans for Wi-Fi for about 2.5 s, reads the battery
 * for about a second and contacts the panel before it prints anything). The
 * 13.3-inch board was not measured; its panel contact adds two bounded waits
 * of its own, so the wait is a little over three times the measured time
 * rather than a little over it. A design default, not a measurement.
 */
export const NO_MARKER_WAIT_MS = 15000;

/**
 * How long after the first start marker the whole block may take. The board
 * prints the five lines of a block back to back, in well under a
 * millisecond, and prints the block again every 2000 ms for 12 s, so a block
 * that lost a line to a late open or a cut is complete again within one
 * repeat. Four repeat intervals leaves room for one more miss. A design
 * default, not a measurement.
 */
export const COMPLETION_WAIT_MS = 8000;

const CHECKS = ["wifi", "battery", "display"];

function unknownChecks() {
  return {
    wifi: { verdict: "unknown", count: null, best: null },
    battery: { verdict: "unknown", millivolts: null },
    display: { verdict: "unknown", reason: "none" },
  };
}

function isTime(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function positive(value, fallback) {
  return typeof value === "number" && Number.isFinite(value) && value > 0 ? value : fallback;
}

/** The three checks of a complete block, as the snapshot shows them. */
function checksOf(block) {
  return {
    wifi: { verdict: block.wifi.verdict, count: block.wifi.count, best: block.wifi.best },
    battery: { verdict: block.battery.verdict, millivolts: block.battery.millivolts },
    display: { verdict: block.display.verdict, reason: block.display.reason },
  };
}

/** The failed checks in the fixed order, each with its reason word. */
function failedOf(checks) {
  const failed = [];
  for (const name of CHECKS) {
    if (checks[name].verdict !== "failed") continue;
    failed.push({ check: name, reason: name === "display" ? checks.display.reason : "none" });
  }
  return failed;
}

/**
 * One self-test run. Options: noMarkerWaitMs and completionWaitMs replace the
 * defaults. Every method that changes the model returns the new snapshot.
 *
 * States: waiting (no start marker yet), running (a start marker seen, the
 * block not complete), passed and failed (a complete block), not_reported (the
 * frame printed no usable start marker: silent, another version, or the board
 * went away before printing one), lost (the frame vanished or went quiet after
 * a start marker, or its port never came back), skipped (the administrator
 * skipped). A run that ends without a complete block never counts as a failed
 * check: its three checks stay "unknown".
 *
 * snapshot() returns { state, reason, checks, failedChecks, confirmed,
 * canRerun, canContinueAnyway }. reason is one of none, no_marker, version,
 * device_lost, never_back, timeout. checks holds, per check, a verdict word
 * (ok, failed or unknown) and bounded numbers or a reason word; failedChecks
 * lists the failed ones in the order wifi, battery, display; confirmed lists
 * the failed checks the administrator confirmed one by one with confirm().
 * Everything in it is a fixed word, a bounded integer, null or a boolean.
 */
export function createSelfTest(options = {}) {
  const noMarkerWait = positive(options.noMarkerWaitMs, NO_MARKER_WAIT_MS);
  const completionWait = positive(options.completionWaitMs, COMPLETION_WAIT_MS);
  let state;
  let reason;
  let openedAt;
  let startedAt;
  let block;
  let checks;
  let failed;
  let confirmed;
  let split;

  function reset(openTime) {
    state = "waiting";
    reason = "none";
    openedAt = openTime;
    startedAt = null;
    block = null;
    checks = unknownChecks();
    failed = [];
    confirmed = new Set();
    split = createLineSplitter();
  }

  const live = () => state === "waiting" || state === "running";

  function end(finalState, finalReason) {
    state = finalState;
    reason = finalReason;
    block = null;
    split = null;
  }

  function finishBlock() {
    if (!block || !block.wifi || !block.battery || !block.display) {
      block = null;
      return;
    }
    checks = checksOf(block);
    failed = failedOf(checks);
    end(failed.length === 0 ? "passed" : "failed", "none");
  }

  function keep(record) {
    const name = record.kind;
    if (!block) return;
    // A check printed twice cannot be told apart from a damaged block.
    block = block[name] ? null : { ...block, [name]: record };
  }

  function handle(record, now) {
    if (record === null) return;
    if (record.kind === "start") {
      if (state === "waiting") {
        state = "running";
        startedAt = now;
      }
      block = {};
    } else if (record.kind === "other_version") {
      if (state === "waiting") end("not_reported", "version");
    } else if (state === "running") {
      if (record.kind === "end") finishBlock();
      else keep(record);
    }
  }

  function expire(now) {
    if (!isTime(now)) return;
    if (state === "waiting" && openedAt !== null && now >= openedAt + noMarkerWait) {
      end("not_reported", "no_marker");
    } else if (state === "running" && now >= startedAt + completionWait) {
      end("lost", "timeout");
    }
  }

  function snapshot() {
    return {
      state,
      reason,
      checks: structuredClone(checks),
      failedChecks: failed.map((item) => ({ ...item })),
      confirmed: CHECKS.filter((name) => confirmed.has(name)),
      canRerun: state === "failed" || state === "not_reported" || state === "lost",
      canContinueAnyway: state === "failed" && failed.every((item) => confirmed.has(item.check)),
    };
  }

  reset(null);

  return {
    /** The reader opened at `now`: the no-marker wait runs from here. */
    opened(now) {
      if (state === "waiting" && isTime(now)) openedAt = now;
      return snapshot();
    },
    /** Decoded console text arrived at `now`. */
    feed(text, now) {
      if (!isTime(now)) return snapshot();
      expire(now);
      if (!live()) return snapshot();
      for (const line of split(text)) {
        handle(parseLine(line), now);
        if (!live()) break;
      }
      return snapshot();
    },
    /** Time passed: apply the deadlines. */
    tick(now) {
      expire(now);
      return snapshot();
    },
    /** The reader reported that the device went away (it may come back). */
    readerLost(now) {
      expire(now);
      if (state === "waiting") end("not_reported", "device_lost");
      else if (state === "running") end("lost", "device_lost");
      return snapshot();
    },
    /** The reader reported that the port never came back. */
    readerGone(now) {
      expire(now);
      if (live()) end("lost", "never_back");
      return snapshot();
    },
    /** The administrator skipped the self-test. Final. */
    skip() {
      if (live()) end("skipped", "none");
      return snapshot();
    },
    /** Start again from `now`: all partial and final data is dropped. */
    rerun(now) {
      if (state !== "skipped") reset(isTime(now) ? now : null);
      return snapshot();
    },
    /** The administrator confirmed one failed check by name. */
    confirm(check) {
      if (state === "failed" && failed.some((item) => item.check === check)) confirmed.add(check);
      return snapshot();
    },
    snapshot,
    /** The earliest time at which tick() would change the state, or null. */
    nextDeadline() {
      if (state === "waiting" && openedAt !== null) return openedAt + noMarkerWait;
      if (state === "running") return startedAt + completionWait;
      return null;
    },
  };
}
