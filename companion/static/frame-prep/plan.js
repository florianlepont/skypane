/*
 * SkyPane companion - frame-prep/plan.js.
 *
 * The checks that run before a frame is written, as pure functions:
 *
 *   verifyDownloads  every downloaded file is the size and SHA-256 the
 *                    manifest published;
 *   checkSignature   the app image carries the signature block of the release
 *                    key (the modulus pinned in signing-key.js);
 *   checkBoard       the chip that answered is the family and flash size of
 *                    the chosen hardware type;
 *   buildWritePlan   the regions to write, in order, from the manifest alone;
 *   nvsClearRegion   the one region a self-test re-run writes: the main nvs
 *                    region, erased, from the manifest alone.
 *
 * Each returns { ok: true, ... } or { ok: false, code, name? }: a code and,
 * where it helps, the name of the file or region, never a value. The
 * signature sector is read the way server/firmware/image.py reads it. The RSA
 * signature itself is not verified here (the frame verifies it at boot and
 * CI verifies it at release); comparing the embedded modulus is a defence in
 * depth against an image built for another key. All of this protects against
 * registry content that differs from what was published and against the
 * wrong board; a page served by a compromised companion could skip it.
 */
import { crc32 } from "./nvs-image.js";
import { PUBLIC_MODULUS_HEX } from "./signing-key.js";

const IMAGE_MAGIC = 0xe9;
const HEADER_BYTES = 24;
const SEGMENT_HEADER_BYTES = 8;
const DESCRIPTOR_BYTES = 256;
const MIN_IMAGE_BYTES = HEADER_BYTES + SEGMENT_HEADER_BYTES + DESCRIPTOR_BYTES;
const HASH_APPENDED_AT = 23;
const HASH_BYTES = 32;
const SECTOR_BYTES = 4096;
const SIGNATURE_MAGIC = [0xe7, 0x02];
const SIGNATURE_DIGEST = [4, 36];
const SIGNATURE_MODULUS = [36, 420];
const SIGNATURE_CRC_AT = 1196;
const MIB = 1024 * 1024;

// The files of a release, in the order they are written: the boot chain first
// and the app last, so a write that stops early leaves a chip that cannot
// start the app rather than one that starts a half-written one.
const FILE_ORDER = ["bootloader", "partition_table", "ota_data", "app"];

function refusal(code, name) {
  return name === undefined ? { ok: false, code } : { ok: false, code, name };
}

function toHex(bytes) {
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function sha256Hex(bytes) {
  return toHex(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)));
}

/** Every manifest file is present with the published size and SHA-256. */
export async function verifyDownloads(manifest, files) {
  for (const file of manifest.files) {
    const bytes = files[file.name];
    if (!(bytes instanceof Uint8Array)) return refusal("missing_file", file.name);
    if (bytes.length !== file.size) return refusal("size_mismatch", file.name);
    if ((await sha256Hex(bytes)) !== file.sha256) return refusal("hash_mismatch", file.name);
  }
  return { ok: true };
}

function u32(bytes, offset) {
  return new DataView(bytes.buffer, bytes.byteOffset).getUint32(offset, true);
}

/** Offset just past an app image's checksum and appended hash, or -1 when a segment runs past the end. */
function imageEnd(data) {
  let offset = HEADER_BYTES;
  for (let segment = 0; segment < data[1]; segment += 1) {
    if (offset + SEGMENT_HEADER_BYTES > data.length) return -1;
    offset += SEGMENT_HEADER_BYTES + u32(data, offset + 4);
    if (offset > data.length) return -1;
  }
  let end = (offset + 1 + 15) & ~15;
  if (data[HASH_APPENDED_AT] === 1) end += HASH_BYTES;
  return end > data.length ? -1 : end;
}

function sameBytes(left, right) {
  return left.length === right.length && left.every((byte, index) => byte === right[index]);
}

function hexToBytes(hex) {
  const bytes = new Uint8Array(hex.length / 2);
  for (let index = 0; index < bytes.length; index += 1) {
    bytes[index] = parseInt(hex.slice(index * 2, index * 2 + 2), 16);
  }
  return bytes;
}

async function signatureSectorProblem(data, sectorAt) {
  const sector = data.subarray(sectorAt);
  if (sector[0] !== SIGNATURE_MAGIC[0] || sector[1] !== SIGNATURE_MAGIC[1]) {
    return "bad_signature_block";
  }
  if (crc32(sector.subarray(0, SIGNATURE_CRC_AT)) !== u32(sector, SIGNATURE_CRC_AT)) {
    return "bad_signature_block";
  }
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", data.subarray(0, sectorAt)));
  if (!sameBytes(digest, sector.subarray(...SIGNATURE_DIGEST))) return "bad_digest";
  return null;
}

/**
 * The app image has a signature sector whose embedded modulus is the release
 * key's. Codes: not_an_image, truncated, unsigned, bad_signature_block,
 * bad_digest, foreign_key.
 */
export async function checkSignature(data, expectedHex = PUBLIC_MODULUS_HEX) {
  if (!(data instanceof Uint8Array) || data.length < MIN_IMAGE_BYTES || data[0] !== IMAGE_MAGIC
      || data[1] === 0) {
    return refusal("not_an_image");
  }
  const end = imageEnd(data);
  if (end < 0) return refusal("truncated");
  if (data.length === end) return refusal("unsigned");
  const sectorAt = (end + SECTOR_BYTES - 1) & ~(SECTOR_BYTES - 1);
  if (data.length !== sectorAt + SECTOR_BYTES) return refusal("truncated");
  const problem = await signatureSectorProblem(data, sectorAt);
  if (problem) return refusal(problem);
  const embedded = Uint8Array.from(data.subarray(sectorAt + SIGNATURE_MODULUS[0], sectorAt + SIGNATURE_MODULUS[1])).reverse();
  return sameBytes(embedded, hexToBytes(expectedHex)) ? { ok: true } : refusal("foreign_key");
}

/**
 * The chip that answered is the manifest's family, and its flash is at least
 * the manifest's size (a board may carry more flash than the image header
 * declares; the image is written with its own flash parameters unchanged).
 * `expected` is the manifest's chip ({family, flash_mb}); `found` is what the
 * flasher read ({family, flashMb}, either may be null when it could not tell).
 */
export function checkBoard(expected, found) {
  if (found.family !== expected.family) return refusal("wrong_chip");
  if (found.flashMb === null || found.flashMb < expected.flash_mb) return refusal("wrong_flash");
  return { ok: true };
}

function manifestRegion(manifest, name) {
  const region = manifest.regions && manifest.regions[name];
  const valid = region && Number.isInteger(region.offset) && Number.isInteger(region.size);
  return valid ? region : null;
}

function filesToWrite(manifest, files) {
  const regions = [];
  for (const name of FILE_ORDER) {
    const entry = manifest.files.find((file) => file.name === name);
    const bytes = files[name];
    if (!entry || !(bytes instanceof Uint8Array)) return refusal("missing_file", name);
    if (bytes.length !== entry.size) return refusal("bad_length", name);
    regions.push({ name, address: entry.offset, data: bytes });
  }
  return { ok: true, regions };
}

function boundsProblem(regions, flashBytes) {
  for (const region of regions) {
    const fits = Number.isInteger(region.address) && region.address >= 0
      && region.data.length > 0 && region.address + region.data.length <= flashBytes;
    if (!fits) return refusal("out_of_flash", region.name);
  }
  const byAddress = [...regions].sort((left, right) => left.address - right.address);
  for (let index = 1; index < byAddress.length; index += 1) {
    const before = byAddress[index - 1];
    if (before.address + before.data.length > byAddress[index].address) return refusal("overlap");
  }
  return null;
}

function erasedNvs(nvs) {
  return { name: "nvs", address: nvs.offset, data: new Uint8Array(nvs.size).fill(0xff) };
}

/**
 * The regions to write, in order: the four files, an erase of the main nvs
 * region and the secret image, each at the manifest's offset with the
 * manifest's length. Refused when a region is missing, has another length,
 * overlaps another or lies outside the flash the manifest declares.
 * Returns { ok: true, regions: [{name, address, data}] }.
 */
export function buildWritePlan(manifest, files, secretImage) {
  const built = filesToWrite(manifest, files);
  if (!built.ok) return built;
  const regions = built.regions;
  const nvs = manifestRegion(manifest, "nvs");
  if (!nvs) return refusal("missing_region", "nvs");
  const secret = manifestRegion(manifest, "secret");
  if (!secret) return refusal("missing_region", "secret");
  if (!(secretImage instanceof Uint8Array) || secretImage.length !== secret.size) {
    return refusal("bad_length", "secret");
  }
  regions.push(erasedNvs(nvs));
  regions.push({ name: "secret", address: secret.offset, data: secretImage });
  const problem = boundsProblem(regions, manifest.chip.flash_mb * MIB);
  return problem || { ok: true, regions };
}

/**
 * The main nvs region alone, erased (every byte 0xff) at the manifest's offset
 * and with its length, so a frame that has it erased repeats its first start.
 * It holds neither the secret region nor any file. Refused like buildWritePlan
 * when the region is missing or lies outside the declared flash. Returns
 * { ok: true, region: {name, address, data} }.
 */
export function nvsClearRegion(manifest) {
  const nvs = manifest && manifestRegion(manifest, "nvs");
  if (!nvs) return refusal("missing_region", "nvs");
  const flashMb = manifest.chip && manifest.chip.flash_mb;
  if (!Number.isInteger(flashMb)) return refusal("out_of_flash", "nvs");
  const region = erasedNvs(nvs);
  const problem = boundsProblem([region], flashMb * MIB);
  return problem || { ok: true, region };
}
