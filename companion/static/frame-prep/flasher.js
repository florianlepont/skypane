/*
 * SkyPane companion - frame-prep/flasher.js.
 *
 * A thin wrapper over the vendored esptool-js library: connect to a frame
 * over a serial port, write flash regions, have the chip's own MD5 command
 * digest each written range and compare it with the MD5 of the bytes sent,
 * then reset the chip and release the port. The port is an argument, never
 * fetched here: production passes the object returned by
 * navigator.serial.requestPort(), a test injects a fake with the same shape.
 * No flash byte is read back over the link; only a 16-byte digest crosses it.
 * lastPort() returns the port of the last session, the same object the library
 * and the console reader use; the page may pass it to connect() again but must
 * never close it itself.
 *
 * Tracing and debug logging stay off on purpose. With either on, the library
 * hex-dumps every transferred byte to the console, and the written image
 * carries the frame's enrolment secret. The terminal sink receives progress
 * lines for the page to show; no written byte ever reaches it, and neither does
 * any text the frame prints afterwards: the console reader below hands decoded
 * text to one callback and to nothing else.
 *
 * One session at a time: connect() replaces any earlier session. Every error
 * leaving this module is a step name and, for a failed check, a region name.
 * The library's own error text reaches the caller only as a `detail`, cut to a
 * short line with every long run of letters and digits removed, because a
 * library message can in principle quote what was being written.
 */
import { ESPLoader, Transport } from "/static/vendor/esptool-js/bundle.js";
import { md5Hex } from "./md5.js";

// Equal rates keep the host from reopening the port at a new speed, which a
// USB serial device does not need.
const BAUD_RATE = 115200;

// Upper bound for each step of finish(): a lost device can leave the library
// waiting on a stream that will never answer, and the page must not wait with it.
const FINISH_STEP_TIMEOUT_MS = 3000;

// A region whose digest differs is written and checked again at most this many times.
const MAX_RETRIES = 2;

// A detail longer than this is cut; a run of this many letters, digits or
// base64 characters is not a word of a message and is dropped.
const MAX_DETAIL_LENGTH = 160;
const LONG_RUN = /[0-9A-Za-z+/=_-]{24,}/g;

// The frame's USB port is lost and found again at every restart, so the console
// is read on a port opened again, not on the handle the flash went over. These
// values come from a bench run on the 7.3-inch frame's board, the only board
// measured; the 13.3-inch board was not, and the reader does not know which
// board it listens to, so each value is the safer of what was seen:
//  - the same port object reopened 3 to 4 ms after the restart, and after a
//    deep sleep the board was gone for about 20 s (lost 16.4 s after the open,
//    back 20.4 s later); the window allows 25 s, the interval is short enough
//    to catch the first complete block (about 4.3 s after the restart);
//  - the port opened with DTR and RTS left as they were yields no byte at all
//    (six runs of six), and with both released it yields data (six of six);
//  - after a loss the earlier port object failed on every attempt and the
//    entry of the granted-ports list with the same vendor and product opened.
const CONSOLE_REOPEN_WINDOW_MS = 25000;
const CONSOLE_REOPEN_INTERVAL_MS = 250;
// A frame prints a few hundred bytes of console per block, a few blocks per
// awake window; this is generous for that and small for a board that never
// stops printing, whose text the page would otherwise buffer without end.
export const CONSOLE_BYTE_BUDGET = 65536;

let session = null;
// The port of the last session, kept after finish() releases it: the console
// is read on the object the page was given, never on one the page fetched.
// lastPort() hands the same object to the page for a re-run; forgetPort() drops it.
let keptPort = null;
let activeReader = null;

/**
 * A failure of the write or verify stage: `step` is "write" or "verify".
 * `region` names the region being written or that did not read back, or is ""
 * when none is known; `detail` is the underlying error's message, shortened, or
 * "" when there is none.
 */
export class FlashStepError extends Error {
  constructor(step, region, detail) {
    super(step);
    this.step = step;
    this.region = region || "";
    this.detail = detail || "";
  }
}

/** One short line of an error's message, safe to show: no data, no long tokens. */
function detailOf(error) {
  const text = String(error && error.message ? error.message : error);
  return text.replace(LONG_RUN, "...").replace(/\s+/g, " ").trim().slice(0, MAX_DETAIL_LENGTH);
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
  session = { transport, loader, port };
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
 * An event for the page to show: only the stage, a region's name and counts,
 * never a byte of what is written or a digest. `written` and `total` are the
 * library's own counts for a write event and null for any other; `index` and
 * `count` place the region in the regions of this pass; `attempt` is 0 for the
 * first write and 1 or 2 for a region written again. A display handler that
 * throws must not fail the write, so its error is dropped here.
 */
function emitter(options, attempt) {
  const onEvent = options.onEvent || (() => {});
  return (stage, region, index, count, written = null, total = null) => {
    try {
      onEvent({ stage, region, written, total, attempt, index, count });
    } catch (_ignored) {
      // The write goes on whatever the page does with the event.
    }
  };
}

/**
 * Write regions [{name, address, data}] to flash with compression, leaving
 * the image's own flash parameters untouched.
 * A failure rejects with a FlashStepError of step "write" naming the region
 * whose erase or write was under way (the first region when nothing was
 * announced yet), with the library's message shortened as its detail.
 * Options: onProgress(regionIndex, written, total) with the library's own
 * index; onEvent(event) with an "erase" event naming a region before its
 * first byte is reported and a "write" event for each library callback (the
 * region's name stays right when a retry passes fewer regions); attempt, the
 * number of this pass, copied into each event. The library erases a region
 * inside the command that precedes its first callback, so the erase of the
 * next region is announced when the previous region's last callback arrives.
 */
export async function writeRegions(regions, options = {}) {
  const { loader } = requireSession();
  const onProgress = options.onProgress || (() => {});
  const emit = emitter(options, options.attempt || 0);
  const count = regions.length;
  // The region of the last event is the one whose erase or write was under way.
  let current = "";
  const announce = (stage, index, written = null, total = null) => {
    current = regions[index].name;
    emit(stage, current, index, count, written, total);
  };
  if (count > 0) announce("erase", 0);
  try {
    await loader.writeFlash({
      fileArray: regions.map((region) => ({ address: region.address, data: region.data })),
      flashSize: "keep",
      flashMode: "keep",
      flashFreq: "keep",
      eraseAll: false,
      compress: true,
      reportProgress: (index, written, total) => {
        onProgress(index, written, total);
        announce("write", index, written, total);
        if (written >= total && index + 1 < count) announce("erase", index + 1);
      },
    });
  } catch (error) {
    throw new FlashStepError("write", current, detailOf(error));
  }
}

/**
 * Ask the chip for the MD5 of each region's written range and compare it with
 * the MD5 of the bytes that were sent. Returns [{name, address, length,
 * expected, actual, match}] in region order, both digests as lower-case hex.
 * Options: onEvent, attempt; a "verify" event names each region before the
 * chip is asked for its digest. A digest that cannot be had rejects with a
 * FlashStepError of step "verify" naming that region.
 */
export async function verifyRegions(regions, options = {}) {
  const { loader } = requireSession();
  const emit = emitter(options, options.attempt || 0);
  const verdicts = [];
  for (const [index, region] of regions.entries()) {
    emit("verify", region.name, index, regions.length);
    const expected = md5Hex(region.data);
    let actual;
    try {
      actual = String(await loader.flashMd5sum(region.address, region.data.length)).toLowerCase();
    } catch (error) {
      throw new FlashStepError("verify", region.name, detailOf(error));
    }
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
 * Write the regions and check each with the chip's MD5, writing again the
 * regions whose digest differs, at most MAX_RETRIES times each. Resolves with
 * {retries} when every region's digest matched. Rejects with a FlashStepError:
 * step "write" when the library failed to write (the region being written in
 * `region`), "verify" when the chip's digest could not be had or when a region
 * still differed after its last retry (its name in `region`). A library
 * failure carries its message as `detail`. Options: onStage("writing" | "verifying"), onProgress, onEvent.
 */
export async function writeVerified(regions, options = {}) {
  const stage = options.onStage || (() => {});
  let pending = regions;
  for (let retries = 0; ; retries += 1) {
    stage("writing");
    await writeRegions(pending, { ...options, attempt: retries });
    stage("verifying");
    let verdicts;
    try {
      verdicts = await verifyRegions(pending, { ...options, attempt: retries });
    } catch (error) {
      throw error instanceof FlashStepError ? error : new FlashStepError("verify", "", detailOf(error));
    }
    const differing = new Set(verdicts.filter((verdict) => !verdict.match).map((v) => v.name));
    if (differing.size === 0) return { retries };
    if (retries === MAX_RETRIES) throw new FlashStepError("verify", [...differing][0]);
    pending = pending.filter((region) => differing.has(region.name));
  }
}

/**
 * Reset the chip so it runs the new image, then release the port. Safe to
 * call twice and after a failed write; a port that is already gone is not an
 * error, and a lost device cannot keep it waiting beyond a few seconds. When
 * the library cannot close the port (it gives up when its stream has failed),
 * the port is closed here. An active console reader is stopped first, so the
 * port it holds is closed too.
 */
export async function finish() {
  await stopListening();
  const current = session;
  session = null;
  if (!current) return;
  keptPort = current.port;
  try {
    await withTimeout(current.loader.after("hard_reset"), FINISH_STEP_TIMEOUT_MS);
  } catch (_ignored) {
    // The link may already be lost; the port is released below either way.
  }
  let released = false;
  try {
    await withTimeout(
      current.transport.disconnect().then(() => { released = true; }),
      FINISH_STEP_TIMEOUT_MS,
    );
  } catch (_ignored) {
    // The library stops before closing the port when its stream has failed.
  }
  if (released) return;
  try {
    await withTimeout(current.port.close(), FINISH_STEP_TIMEOUT_MS);
  } catch (_ignored) {
    // A lost device has no port left to close.
  }
}

async function stopListening() {
  const current = activeReader;
  activeReader = null;
  if (current) await current.stop();
}

async function closeQuietly(port) {
  try {
    await withTimeout(port.close(), FINISH_STEP_TIMEOUT_MS);
  } catch (_ignored) {
    // A lost device has no port left to close.
  }
}

// After a loss the browser lists the board as a new port object. The granted
// port to use instead is the one entry with the same vendor and product, and
// only when the known object is no longer listed and exactly one entry fits:
// with two, the page cannot tell which board is on the cable and does not guess.
async function replacementFor(port) {
  let granted;
  try {
    granted = await navigator.serial.getPorts();
  } catch (_ignored) {
    return null;
  }
  if (granted.includes(port)) return null;
  const { usbVendorId, usbProductId } = port.getInfo();
  if (usbVendorId === undefined || usbProductId === undefined) return null;
  const same = granted.filter((candidate) => {
    const info = candidate.getInfo();
    return info.usbVendorId === usbVendorId && info.usbProductId === usbProductId;
  });
  return same.length === 1 ? same[0] : null;
}

/**
 * One read of the console after the restart. States, each reported once and in
 * this order: "opening" (retrying the open), then "open" (read under way) or
 * "gone" (the window ended without an open); after "open", "lost" (the stream
 * ended or errored, or the byte budget was reached) or "closed" (stop). "lost",
 * "gone" and "closed" are final, and the port is closed by the time stop() has
 * resolved. A failing callback never ends the read.
 */
class ConsoleReader {
  constructor(port, options) {
    this.port = port;
    this.onText = options.onText || (() => {});
    this.onState = options.onState || (() => {});
    this.windowMs = options.windowMs ?? CONSOLE_REOPEN_WINDOW_MS;
    this.intervalMs = options.intervalMs ?? CONSOLE_REOPEN_INTERVAL_MS;
    this.state = null;
    this.over = false;
    this.opened = null;
    this.streamReader = null;
    this.windowTimer = null;
    this.sleeper = null;
    this.closing = null;
    this.bytes = 0;
    this.onHide = () => { this.stop(); };
    this.run().catch(() => this.end("lost"));
  }

  report(state) {
    this.state = state;
    try {
      this.onState(state);
    } catch (_ignored) {
      // The read goes on whatever the page does with a state.
    }
  }

  emit(text) {
    if (!text || this.over) return;
    try {
      this.onText(text);
    } catch (_ignored) {
      // The read goes on whatever the page does with the text.
    }
  }

  async run() {
    this.report("opening");
    window.addEventListener("pagehide", this.onHide);
    this.windowTimer = setTimeout(() => {
      if (!this.opened) this.end("gone");
    }, this.windowMs);
    while (!this.over) {
      if (await this.attempt()) {
        this.report("open");
        await this.read();
        return;
      }
      if (!this.over) await this.sleep(this.intervalMs);
    }
  }

  sleep(ms) {
    return new Promise((resolve) => {
      const timer = setTimeout(() => { this.sleeper = null; resolve(); }, ms);
      this.sleeper = { timer, resolve };
    });
  }

  // Opens the known port object, or else the one granted port that replaced it.
  async attempt() {
    if (await this.tryOpen(this.port)) return true;
    if (this.over) return false;
    const other = await replacementFor(this.port);
    if (!other || this.over || !(await this.tryOpen(other))) return false;
    this.port = other;
    keptPort = other;
    return true;
  }

  async tryOpen(port) {
    try {
      await port.open({ baudRate: BAUD_RATE });
    } catch (_ignored) {
      return false;
    }
    if (this.over) {
      await closeQuietly(port);
      return false;
    }
    this.opened = port;
    try {
      await port.setSignals({ dataTerminalReady: false, requestToSend: false });
    } catch (_ignored) {
      await this.closeOpened();
      return false;
    }
    return !this.over;
  }

  async closeOpened() {
    const port = this.opened;
    this.opened = null;
    if (port) await closeQuietly(port);
  }

  async read() {
    const decoder = new TextDecoder("utf-8");
    let cut = false;
    try {
      this.streamReader = this.opened.readable.getReader();
      while (!this.over) {
        const { value, done } = await this.streamReader.read();
        if (done) break;
        cut = !this.forward(decoder, value);
        if (cut) break;
      }
    } catch (_ignored) {
      // The device was lost under the read.
    }
    if (!cut) this.emit(decoder.decode());
    await this.end("lost");
  }

  // Forwards the decoded text of one chunk and says whether the budget still
  // has room; the chunk that crosses the budget is forwarded only up to it.
  forward(decoder, value) {
    const room = CONSOLE_BYTE_BUDGET - this.bytes;
    const taken = value.length > room ? value.subarray(0, room) : value;
    this.bytes += taken.length;
    this.emit(decoder.decode(taken, { stream: true }));
    return value.length <= room;
  }

  // Reaches the final state `state`, once: the port is released and what was
  // buffered is dropped. "closed" is reported after the port is closed, the
  // others as soon as the loss or the end of the window is known.
  end(state) {
    if (this.over) return this.closing;
    this.over = true;
    clearTimeout(this.windowTimer);
    window.removeEventListener("pagehide", this.onHide);
    if (this.sleeper) {
      clearTimeout(this.sleeper.timer);
      this.sleeper.resolve();
      this.sleeper = null;
    }
    if (state !== "closed") this.report(state);
    this.closing = this.release().then(() => {
      if (state === "closed") this.report(state);
    });
    return this.closing;
  }

  async release() {
    const streamReader = this.streamReader;
    this.streamReader = null;
    if (streamReader) {
      try {
        await withTimeout(streamReader.cancel(), FINISH_STEP_TIMEOUT_MS);
      } catch (_ignored) {
        // A stream that already failed cannot be cancelled.
      }
      try {
        streamReader.releaseLock();
      } catch (_ignored) {
        // Nothing is waiting on the lock any more.
      }
    }
    await this.closeOpened();
  }

  stop() {
    return this.end("closed");
  }
}

/**
 * Read what the frame prints after its restart, on the port of the last
 * session (finish() keeps it). The port is opened again, retrying every
 * `intervalMs` for `windowMs` while the board comes back; DTR and RTS are
 * released right after each open; the stream is decoded as UTF-8 and every
 * decoded chunk goes to onText(text) and nowhere else: not to the library's
 * terminal sink, the page, storage or a request. At most CONSOLE_BYTE_BUDGET
 * bytes are forwarded. onState(state) receives "opening", "open", "lost",
 * "gone" and "closed" (see ConsoleReader). A reader that opens late misses the
 * lines already printed and gets the repeats. Resolves with {stop(), state}:
 * stop() cancels the read, closes the port and may be called any number of
 * times; so do connect(), finish() and leaving the page.
 */
export async function listen(options = {}) {
  await stopListening();
  if (!keptPort) throw new Error("no port to listen on");
  const reader = new ConsoleReader(keptPort, options);
  activeReader = reader;
  return { stop: () => reader.stop(), get state() { return reader.state; } };
}

/**
 * The port of the last session, or null when there is none (no session has
 * ended, or forgetPort() was called). It is the very object the library used
 * and the console reader reopens, so the page only passes it to connect() and
 * never closes it: finish() and the reader own its lifetime.
 */
export function lastPort() {
  return keptPort;
}

/** Drop the kept port: the next listen() has nothing to open until a session ends. */
export function forgetPort() {
  keptPort = null;
}
