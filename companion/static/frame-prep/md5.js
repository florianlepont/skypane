/*
 * SkyPane companion - frame-prep/md5.js.
 *
 * MD5 (RFC 1321) of a byte array, as 32 lower-case hex characters. The browser's
 * crypto.subtle does not offer MD5, and the flasher stub's own flash check
 * (esptool's "calculate md5sum" command) answers with exactly this digest, so
 * the page computes the same one over the bytes it wrote and compares the two.
 * The digest only detects a flash that did not take the written bytes; it is
 * not used for anything an attacker could aim at.
 *
 * No dependency, no DOM; the input is never copied or logged.
 */

// Left-rotation of each of the 64 steps, four groups of 16.
const SHIFTS = [
  7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22,
  5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20,
  4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23,
  6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21,
];

// floor(abs(sin(i + 1)) * 2^32), written out so no engine's sin() can matter.
const CONSTANTS = Int32Array.from([
  0xd76aa478, 0xe8c7b756, 0x242070db, 0xc1bdceee, 0xf57c0faf, 0x4787c62a, 0xa8304613, 0xfd469501,
  0x698098d8, 0x8b44f7af, 0xffff5bb1, 0x895cd7be, 0x6b901122, 0xfd987193, 0xa679438e, 0x49b40821,
  0xf61e2562, 0xc040b340, 0x265e5a51, 0xe9b6c7aa, 0xd62f105d, 0x02441453, 0xd8a1e681, 0xe7d3fbc8,
  0x21e1cde6, 0xc33707d6, 0xf4d50d87, 0x455a14ed, 0xa9e3e905, 0xfcefa3f8, 0x676f02d9, 0x8d2a4c8a,
  0xfffa3942, 0x8771f681, 0x6d9d6122, 0xfde5380c, 0xa4beea44, 0x4bdecfa9, 0xf6bb4b60, 0xbebfbc70,
  0x289b7ec6, 0xeaa127fa, 0xd4ef3085, 0x04881d05, 0xd9d4d039, 0xe6db99e5, 0x1fa27cf8, 0xc4ac5665,
  0xf4292244, 0x432aff97, 0xab9423a7, 0xfc93a039, 0x655b59c3, 0x8f0ccc92, 0xffeff47d, 0x85845dd1,
  0x6fa87e4f, 0xfe2ce6e0, 0xa3014314, 0x4e0811a1, 0xf7537e82, 0xbd3af235, 0x2ad7d2bb, 0xeb86d391,
]);

const BLOCK = 64;

/** Fold the 64-byte block of `view` at `offset` into `state` (four Int32 words). */
function compress(state, view, offset, words) {
  for (let i = 0; i < 16; i += 1) words[i] = view.getInt32(offset + 4 * i, true);
  let [a, b, c, d] = state;
  for (let i = 0; i < 64; i += 1) {
    let mixed;
    let word;
    if (i < 16) {
      mixed = (b & c) | (~b & d);
      word = i;
    } else if (i < 32) {
      mixed = (d & b) | (~d & c);
      word = (5 * i + 1) % 16;
    } else if (i < 48) {
      mixed = b ^ c ^ d;
      word = (3 * i + 5) % 16;
    } else {
      mixed = c ^ (b | ~d);
      word = (7 * i) % 16;
    }
    const sum = (a + mixed + CONSTANTS[i] + words[word]) | 0;
    const rotated = (sum << SHIFTS[i]) | (sum >>> (32 - SHIFTS[i]));
    a = d;
    d = c;
    c = b;
    b = (b + rotated) | 0;
  }
  state[0] = (state[0] + a) | 0;
  state[1] = (state[1] + b) | 0;
  state[2] = (state[2] + c) | 0;
  state[3] = (state[3] + d) | 0;
}

/** The final one or two blocks: the leftover bytes, 0x80, zeros, the bit length. */
function paddedTail(bytes, fullBlocks) {
  const left = bytes.length - fullBlocks * BLOCK;
  const tail = new Uint8Array(left + 9 > BLOCK ? 2 * BLOCK : BLOCK);
  tail.set(bytes.subarray(fullBlocks * BLOCK));
  tail[left] = 0x80;
  const view = new DataView(tail.buffer);
  view.setUint32(tail.length - 8, (bytes.length * 8) >>> 0, true);
  view.setUint32(tail.length - 4, Math.floor(bytes.length / 0x20000000), true);
  return view;
}

/** The MD5 digest of `bytes` (a Uint8Array) as 32 lower-case hex characters. */
export function md5Hex(bytes) {
  const state = Int32Array.of(0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476);
  const words = new Int32Array(16);
  const fullBlocks = Math.floor(bytes.length / BLOCK);
  const body = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  for (let block = 0; block < fullBlocks; block += 1) compress(state, body, block * BLOCK, words);
  const tail = paddedTail(bytes, fullBlocks);
  for (let offset = 0; offset < tail.byteLength; offset += BLOCK) {
    compress(state, tail, offset, words);
  }
  const digest = new DataView(new ArrayBuffer(16));
  state.forEach((word, index) => digest.setInt32(4 * index, word, true));
  let hex = "";
  for (let i = 0; i < 16; i += 1) hex += digest.getUint8(i).toString(16).padStart(2, "0");
  return hex;
}
