/*
 * SkyPane companion - frame-prep/flasher.js.
 *
 * A thin wrapper over the vendored esptool-js library: connect to a frame
 * over a serial port, write flash regions, read them back and compare their
 * SHA-256 values, then reset the chip and release the port. The port is an
 * argument, never fetched here: production passes the object returned by
 * navigator.serial.requestPort(), a test injects a fake with the same shape.
 *
 * Tracing and debug logging stay off on purpose. With either on, the library
 * hex-dumps every transferred byte to the console, and the written image
 * carries the frame's enrolment secret. The terminal sink receives progress
 * lines for the page to show; no written byte ever reaches it.
 *
 * One session at a time: connect() replaces any earlier session.
 */
import { ESPLoader, Transport } from "/static/vendor/esptool-js/bundle.js";

// Equal rates keep the host from reopening the port at a new speed, which a
// USB serial device does not need.
const BAUD_RATE = 115200;

// Upper bound for each step of finish(): a lost device can leave the library
// waiting on a stream that will never answer, and the page must not wait with it.
const FINISH_STEP_TIMEOUT_MS = 3000;

let session = null;

function toHex(bytes) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

async function sha256Hex(bytes) {
  return toHex(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)));
}

function terminalFor(onLine) {
  const emit = (text) => {
    if (onLine && String(text).trim()) onLine(String(text));
  };
  return { clean() {}, write: emit, writeLine: emit };
}

function withTimeout(promise, ms) {
  let timer = null;
  const deadline = new Promise((resolve) => {
    timer = setTimeout(resolve, ms);
  });
  return Promise.race([promise, deadline]).finally(() => clearTimeout(timer));
}

function requireSession() {
  if (!session) throw new Error("not connected");
  return session;
}

// "ESP32-S3" -> "esp32s3": the spelling the manifest uses for the chip family.
function familyOf(loader) {
  const name = loader.chip && loader.chip.CHIP_NAME;
  return typeof name === "string" ? name.toLowerCase().replace(/-/g, "") : null;
}

// "8MB" -> 8; anything the library cannot size, or sizes below a megabyte, -> null.
async function flashMegabytes(loader) {
  const match = /^(\d+)MB$/.exec(String(await loader.detectFlashSize()));
  return match ? Number(match[1]) : null;
}

/**
 * Connect to the chip on `port`, detect it and read its MAC address, chip
 * family and flash size. Nothing is written. Returns {chip, mac, family,
 * flashMb} with the MAC as aa:bb:cc:dd:ee:ff, the family as "esp32s3" and
 * the flash size in megabytes (null when it could not be told).
 * Options: onLine(text) receives the library's progress lines.
 */
export async function connect(port, options = {}) {
  await finish();
  const transport = new Transport(port, false);
  const loader = new ESPLoader({
    transport,
    baudrate: BAUD_RATE,
    romBaudrate: BAUD_RATE,
    terminal: terminalFor(options.onLine),
    debugLogging: false,
  });
  session = { transport, loader };
  try {
    const chip = await loader.main();
    const mac = await loader.chip.readMac(loader);
    return { chip, mac, family: familyOf(loader), flashMb: await flashMegabytes(loader) };
  } catch (error) {
    await finish();
    throw error;
  }
}

/**
 * Write regions [{name, address, data}] to flash with compression, leaving
 * the image's own flash parameters untouched.
 * Options: onProgress(regionIndex, written, total).
 */
export async function writeRegions(regions, options = {}) {
  const { loader } = requireSession();
  await loader.writeFlash({
    fileArray: regions.map((region) => ({ address: region.address, data: region.data })),
    flashSize: "keep",
    flashMode: "keep",
    flashFreq: "keep",
    eraseAll: false,
    compress: true,
    reportProgress: options.onProgress || (() => {}),
  });
}

/**
 * Read every region back and compare its SHA-256 with the written bytes.
 * Returns [{name, address, length, expected, actual, match}] in region order.
 */
export async function verifyRegions(regions) {
  const { loader } = requireSession();
  const verdicts = [];
  for (const region of regions) {
    const back = await loader.readFlash(region.address, region.data.length);
    const expected = await sha256Hex(region.data);
    const actual = await sha256Hex(back);
    verdicts.push({
      name: region.name,
      address: region.address,
      length: region.data.length,
      expected,
      actual,
      match: expected === actual,
    });
  }
  return verdicts;
}

/**
 * Reset the chip so it runs the new image, then release the port. Safe to
 * call twice and after a failed write; a port that is already gone is not an
 * error, and a lost device cannot keep it waiting beyond a few seconds.
 */
export async function finish() {
  const current = session;
  session = null;
  if (!current) return;
  try {
    await withTimeout(current.loader.after("hard_reset"), FINISH_STEP_TIMEOUT_MS);
  } catch (_ignored) {
    // The link may already be lost; the port is released below either way.
  }
  try {
    await withTimeout(current.transport.disconnect(), FINISH_STEP_TIMEOUT_MS);
  } catch (_ignored) {
    // Closing a lost port can fail; there is nothing left to release.
  }
}
