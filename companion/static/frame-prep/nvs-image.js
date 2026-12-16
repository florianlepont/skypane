/*
 * SkyPane companion - frame-prep/nvs-image.js.
 *
 * Builds the image of the frame's `secret` partition: two pages of the
 * ESP-IDF non-volatile storage format (version 2), laid out as the ESP-IDF
 * generator lays them out: a first page that holds the namespace
 * `skypane` and string items, in this order: `enrol_secret`, `api_base`,
 * then, when given, `claim` (the frame's claim token) and, with it only,
 * `companion` (the https origin of the companion site, where the frame's
 * setup pages send the person on), then, when the first-start self-test is
 * requested, `selftest_req` with the constant value `1`. The frame reads them at boot by name, and a release that does
 * not know a key ignores it. Nothing about a network is accepted here, so
 * none can be written.
 *
 * The enrolment secret is made here and only here: 32 random bytes shown as
 * 64 lowercase hex characters. The claim token is made here too: 16 random
 * bytes as 26 base32 characters (RFC 4648 alphabet, no padding). The server
 * learns the SHA-256 of each text and nothing else. These functions return
 * values and keep no copy.
 */

import { validateApiBase } from "./api-base.js";

const PAGE_BYTES = 4096;
const HEADER_BYTES = 32;
const BITMAP_BYTES = 32;
const ENTRY_BYTES = 32;
const MAX_ENTRIES = 126;
const TYPE_U8 = 0x01;
const TYPE_STRING = 0x21;
const PAGE_FULL = 0xfffffffc;
const VERSION_2 = 0xfe;
const KEY_BYTES = 16;
const SECRET_PATTERN = /^[0-9a-f]{64}$/;
const CLAIM_PATTERN = /^[A-Z2-7]{26}$/;
// An https origin with no path, at most COMPANION_MAX characters, the shape
// the firmware accepts (firmware/main/validate.c fp_companion_origin_valid).
const COMPANION_PATTERN = /^https:\/\/[A-Za-z0-9.-]+(:[0-9]{1,5})?$/;
const COMPANION_MAX = 96;
const BASE32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
// The only inputs the builder takes. There is no place for a network name, a
// password or a static address: anything else is refused rather than ignored.
const ALLOWED_INPUTS = ["secret", "apiBase", "claim", "companion", "selfTest"];

export const NAMESPACE = "skypane";
export const KEY_SECRET = "enrol_secret";
export const KEY_API_BASE = "api_base";
export const KEY_CLAIM = "claim";
export const KEY_COMPANION = "companion";
export const KEY_SELF_TEST_REQUEST = "selftest_req";
export const VALUE_SELF_TEST_REQUEST = "1";

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    table[n] = c >>> 0;
  }
  return table;
})();

/** The same contract as Python's zlib.crc32(data, start). */
export function crc32(data, start = 0) {
  let c = (start ^ 0xffffffff) >>> 0;
  for (const byte of data) c = (CRC_TABLE[(c ^ byte) & 0xff] ^ (c >>> 8)) >>> 0;
  return (c ^ 0xffffffff) >>> 0;
}

function put32(buffer, offset, value) {
  new DataView(buffer.buffer, buffer.byteOffset).setUint32(offset, value >>> 0, true);
}

function entryHeaderCrc(entry) {
  const covered = new Uint8Array(28);
  covered.set(entry.subarray(0, 4), 0);
  covered.set(entry.subarray(8, 32), 4);
  return crc32(covered, 0xffffffff);
}

function keyBytes(key) {
  const encoded = new TextEncoder().encode(key);
  if (encoded.length < 1 || encoded.length > KEY_BYTES - 1) throw new Error("bad_key");
  const out = new Uint8Array(KEY_BYTES);
  out.set(encoded);
  return out;
}

function blankEntry() {
  return new Uint8Array(ENTRY_BYTES).fill(0xff);
}

function namespaceEntry(name) {
  const entry = blankEntry();
  entry[0] = 0;
  entry[1] = TYPE_U8;
  entry[2] = 1;
  entry.set(keyBytes(name), 8);
  entry[24] = 1;
  put32(entry, 4, entryHeaderCrc(entry));
  return entry;
}

function stringEntries(key, value) {
  const data = new Uint8Array([...new TextEncoder().encode(value), 0]);
  const dataEntries = Math.ceil(data.length / ENTRY_BYTES);
  if (1 + dataEntries > MAX_ENTRIES - 1) throw new Error("value_too_long");
  const header = blankEntry();
  header[0] = 1;
  header[1] = TYPE_STRING;
  header[2] = 1 + dataEntries;
  header.set(keyBytes(key), 8);
  header[24] = data.length & 0xff;
  header[25] = data.length >> 8;
  put32(header, 28, crc32(data, 0xffffffff));
  put32(header, 4, entryHeaderCrc(header));
  const entries = [header];
  for (let i = 0; i < dataEntries; i += 1) {
    const entry = blankEntry();
    entry.set(data.subarray(i * ENTRY_BYTES, (i + 1) * ENTRY_BYTES));
    entries.push(entry);
  }
  return entries;
}

function buildNvs(namespace, items, size) {
  if (size % PAGE_BYTES || size < 3 * PAGE_BYTES) throw new Error("bad_size");
  const image = new Uint8Array(size).fill(0xff);
  const entries = [namespaceEntry(namespace)];
  for (const [key, value] of items) entries.push(...stringEntries(key, value));
  if (entries.length > MAX_ENTRIES) throw new Error("too_many_entries");
  // The generator closes every page it starts: the first page (the one with
  // the entries) and a second, empty page are both marked full, with sequence
  // numbers 0 and 1. The frame's firmware reads exactly this layout.
  [0, 1].forEach((sequence) => {
    const header = image.subarray(sequence * PAGE_BYTES, sequence * PAGE_BYTES + HEADER_BYTES);
    put32(header, 0, PAGE_FULL);
    put32(header, 4, sequence);
    header[8] = VERSION_2;
    put32(header, 28, crc32(header.subarray(4, 28), 0xffffffff));
  });
  const bitmap = image.subarray(HEADER_BYTES, HEADER_BYTES + BITMAP_BYTES);
  entries.forEach((entry, index) => {
    image.set(entry, HEADER_BYTES + BITMAP_BYTES + index * ENTRY_BYTES);
    bitmap[index >> 2] &= ~(1 << ((index & 3) * 2));
  });
  return image;
}

function checkedApiBase(apiBase) {
  const verdict = validateApiBase(apiBase);
  if (!verdict.ok) throw new Error(verdict.code);
  return apiBase;
}

/**
 * The secret partition image of `size` bytes holding the secret and the
 * address the frame calls and, when `selfTest` is true, the self-test request;
 * nothing else. `inputs` has the properties `secret` (64 lowercase hex
 * characters) and `apiBase`, and optionally `claim`, `companion` (only with
 * `claim`) and the boolean `selfTest`; any other property throws
 * `unknown_key`, a `selfTest` that is not a boolean throws `bad_self_test`,
 * a malformed `claim` `bad_claim` and a malformed or lone `companion`
 * `bad_companion`. Every error message is a code, never a value.
 */
export function buildSecretImage(inputs, size) {
  if (Object.keys(inputs).some((name) => !ALLOWED_INPUTS.includes(name))) {
    throw new Error("unknown_key");
  }
  if (typeof inputs.secret !== "string" || !SECRET_PATTERN.test(inputs.secret)) {
    throw new Error("bad_secret");
  }
  if ("selfTest" in inputs && typeof inputs.selfTest !== "boolean") {
    throw new Error("bad_self_test");
  }
  if ("claim" in inputs && (typeof inputs.claim !== "string" || !CLAIM_PATTERN.test(inputs.claim))) {
    throw new Error("bad_claim");
  }
  if ("companion" in inputs && (!("claim" in inputs) || typeof inputs.companion !== "string"
      || inputs.companion.length > COMPANION_MAX || !COMPANION_PATTERN.test(inputs.companion))) {
    throw new Error("bad_companion");
  }
  const items = [[KEY_SECRET, inputs.secret], [KEY_API_BASE, checkedApiBase(inputs.apiBase)]];
  if ("claim" in inputs) items.push([KEY_CLAIM, inputs.claim]);
  if ("companion" in inputs) items.push([KEY_COMPANION, inputs.companion]);
  if (inputs.selfTest === true) items.push([KEY_SELF_TEST_REQUEST, VALUE_SELF_TEST_REQUEST]);
  return buildNvs(NAMESPACE, items, size);
}

function toHex(bytes) {
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** SHA-256 of the ASCII text, as 64 lowercase hex characters. */
export async function sha256Hex(text) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return toHex(new Uint8Array(digest));
}

/** A new enrolment secret: 32 random bytes as 64 lowercase hex characters. */
export function newSecretHex() {
  return toHex(crypto.getRandomValues(new Uint8Array(32)));
}

/** A new claim token: 16 random bytes as 26 base32 characters. */
export function newClaimToken() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  let bits = 0;
  let value = 0;
  let out = "";
  for (const byte of bytes) {
    value = (value << 8) | byte;
    bits += 8;
    while (bits >= 5) {
      out += BASE32[(value >>> (bits - 5)) & 31];
      bits -= 5;
    }
  }
  if (bits > 0) out += BASE32[(value << (5 - bits)) & 31];
  return out;
}
