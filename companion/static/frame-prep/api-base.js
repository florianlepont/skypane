/*
 * SkyPane companion - frame-prep/api-base.js.
 *
 * The rule the device address must satisfy before it is written to a frame.
 * It is the rule firmware/provision.sh applies to --api-base, in the same
 * order: https:// followed by at least one more character (http:// is never
 * accepted, because the preparation flow never allows it), at most 127 bytes
 * counted as UTF-8 (the firmware reads the value into a 128-byte buffer that
 * includes the terminating NUL), no comma and no newline.
 *
 * A refusal is a stable code and nothing else, so no value is ever echoed.
 */

const SCHEME = "https://";
const API_BASE_MAX_BYTES = 127;

export const REFUSALS = Object.freeze({
  scheme: "base_scheme",
  length: "base_length",
  comma: "no_comma",
  newline: "no_newline",
});

/** `{ ok: true }`, or `{ ok: false, code }` with one of REFUSALS' values. */
export function validateApiBase(apiBase) {
  if (typeof apiBase !== "string" || !apiBase.startsWith(SCHEME) || apiBase.length <= SCHEME.length) {
    return { ok: false, code: REFUSALS.scheme };
  }
  if (new TextEncoder().encode(apiBase).length > API_BASE_MAX_BYTES) {
    return { ok: false, code: REFUSALS.length };
  }
  if (apiBase.includes(",")) return { ok: false, code: REFUSALS.comma };
  if (apiBase.includes("\n")) return { ok: false, code: REFUSALS.newline };
  return { ok: true };
}
