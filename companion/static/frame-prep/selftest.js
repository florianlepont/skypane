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
