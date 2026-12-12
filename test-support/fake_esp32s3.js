/*
 * A fake ESP32-S3 behind a Web Serial port, for browser tests.
 *
 * Never served by the companion: the browser test support module installs it
 * with an init script, so the failure hooks below exist only inside a test
 * page. It replaces navigator.serial with an object whose requestPort()
 * resolves to a port backed by a model of the chip's ROM loader plus the
 * flasher stub, speaking the real SLIP-framed command protocol, so the real
 * esptool-js library runs unmodified against it. Only the wire is simulated;
 * timing and USB re-enumeration are simulated only by the opt-in playConsole
 * script; silicon behaviour is not.
 *
 * Options come from window.__fakeChipOptions (set by the init script), and
 * window.__fakeChip exposes the recorded activity and the failure hooks.
 */
(() => {
  "use strict";

  const OP = {
    FLASH_BEGIN: 0x02, FLASH_DATA: 0x03, FLASH_END: 0x04,
    MEM_BEGIN: 0x05, MEM_END: 0x06, MEM_DATA: 0x07,
    SYNC: 0x08, WRITE_REG: 0x09, READ_REG: 0x0a,
    SPI_SET_PARAMS: 0x0b, SPI_ATTACH: 0x0d, CHANGE_BAUD: 0x0f,
    FLASH_DEFL_BEGIN: 0x10, FLASH_DEFL_DATA: 0x11, FLASH_DEFL_END: 0x12,
    SPI_FLASH_MD5: 0x13, GET_SECURITY_INFO: 0x14, READ_FLASH: 0xd2,
  };
  const REG_MAC0 = 0x60007044;
  const REG_MAC1 = 0x60007048;
  const REG_SPI_CMD = 0x60002000;
  const REG_SPI_W0 = 0x60002058;
  const ROM_SYNC_VALUE = 0x07071220;
  const SLIP_END = 0xc0;
  const SLIP_ESC = 0xdb;
  const MIB = 1024 * 1024;
  const DEFAULTS = { mac: "02:00:00:00:00:01", flashMb: 8, chipId: 9 };

  function slipEncode(payload) {
    const out = [SLIP_END];
    for (const b of payload) {
      if (b === SLIP_END) out.push(SLIP_ESC, 0xdc);
      else if (b === SLIP_ESC) out.push(SLIP_ESC, 0xdd);
      else out.push(b);
    }
    out.push(SLIP_END);
    return Uint8Array.from(out);
  }

  function slipDecode(raw) {
    const out = [];
    for (let i = 0; i < raw.length; i++) {
      if (raw[i] === SLIP_ESC) out.push(raw[++i] === 0xdc ? SLIP_END : SLIP_ESC);
      else out.push(raw[i]);
    }
    return Uint8Array.from(out);
  }

  function parseMac(mac) {
    if (Array.isArray(mac)) return mac.slice(0, 6);
    return String(mac).split(":").map((part) => parseInt(part, 16));
  }

  function toBytes(value) {
    if (value instanceof Uint8Array) return value;
    if (typeof value === "string") return Uint8Array.from(atob(value), (c) => c.charCodeAt(0));
    return Uint8Array.from(value);
  }

  function toBase64(bytes) {
    let text = "";
    for (let i = 0; i < bytes.length; i += 0x8000) {
      text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    }
    return btoa(text);
  }

  // MD5 of `bytes` as 16 raw bytes, for the stub's flash-digest command. It is
  // written here on purpose and does not import the page's own md5.js: the
  // page's digest and the fake chip's digest must agree on real region data
  // without sharing a line of code, so a bug in either shows up as a mismatch.
  const MD5_SHIFTS = [7, 12, 17, 22, 5, 9, 14, 20, 4, 11, 16, 23, 6, 10, 15, 21];

  function md5(bytes) {
    const k = Array.from({ length: 64 }, (_, i) => Math.floor(Math.abs(Math.sin(i + 1)) * 2 ** 32));
    const padded = new Uint8Array((((bytes.length + 8) >> 6) + 1) << 6);
    padded.set(bytes);
    padded[bytes.length] = 0x80;
    const view = new DataView(padded.buffer);
    view.setUint32(padded.length - 8, (bytes.length * 8) >>> 0, true);
    view.setUint32(padded.length - 4, Math.floor(bytes.length / 0x20000000), true);
    let [a0, b0, c0, d0] = [0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476];
    for (let at = 0; at < padded.length; at += 64) {
      let [a, b, c, d] = [a0, b0, c0, d0];
      for (let i = 0; i < 64; i++) {
        const round = i >> 4;
        const f = [(b & c) | (~b & d), (d & b) | (~d & c), b ^ c ^ d, c ^ (b | ~d)][round];
        const g = [i, (5 * i + 1) % 16, (3 * i + 5) % 16, (7 * i) % 16][round];
        const sum = (a + f + k[i] + view.getUint32(at + 4 * g, true)) >>> 0;
        const shift = MD5_SHIFTS[round * 4 + (i % 4)];
        a = d;
        d = c;
        c = b;
        b = (b + ((sum << shift) | (sum >>> (32 - shift)))) >>> 0;
      }
      a0 = (a0 + a) >>> 0;
      b0 = (b0 + b) >>> 0;
      c0 = (c0 + c) >>> 0;
      d0 = (d0 + d) >>> 0;
    }
    const out = new DataView(new ArrayBuffer(16));
    [a0, b0, c0, d0].forEach((word, index) => out.setUint32(4 * index, word, true));
    return new Uint8Array(out.buffer);
  }

  async function inflate(chunks) {
    const stream = new Blob(chunks).stream().pipeThrough(new DecompressionStream("deflate"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }

  class FakeChip {
    constructor(options) {
      this.configure(options);
    }

    configure(options = {}) {
      const merged = { ...DEFAULTS, ...options };
      this.mac = parseMac(merged.mac);
      this.flashMb = merged.flashMb;
      this.chipId = merged.chipId;
      this.reset();
    }

    // Back to a freshly powered chip with an erased flash; the configuration stays.
    reset() {
      this.flash = new Uint8Array(this.flashMb * MIB).fill(0xff);
      this.stub = false;
      this.session = null;
      this.reading = null;
      this.regs = new Map();
      this.writes = [];
      this.signals = [];
      this.resets = [];
      this.events = [];
      this.flashPayloadBytes = 0;
      this.dropAfter = null;
      this.dropDuring = null;
      this.dropAtVerify = null;
      this.pause = null;
      this.eraseHold = null;
      this.held = null;
      this.failVerify = 0;
      this.dropped = false;
      this.flips = new Map();
      this.readCommands = 0;
      this.md5Commands = 0;
      this.state = { dtr: false, rts: false };
      this.ioZeroArmed = false;
      this.rxBuffer = [];
      this.queue = Promise.resolve();
      this.out = null;
      this.clearConsole();
      this.lookalikes = [];
      this.replacement = null;
    }

    // ---- wire ----

    send(payload) {
      if (this.out && !this.dropped) this.out.enqueue(slipEncode(payload));
    }

    // `status` is the two trailing bytes of a response: 0, 0 for success.
    reply(op, value, data = [], status = [0, 0]) {
      const body = Uint8Array.from([...data, ...status]);
      const packet = new Uint8Array(8 + body.length);
      packet[0] = 1;
      packet[1] = op;
      packet[2] = body.length & 0xff;
      packet[3] = body.length >> 8;
      new DataView(packet.buffer).setUint32(4, value >>> 0, true);
      packet.set(body, 8);
      this.send(packet);
    }

    onHost(bytes) {
      for (const b of bytes) {
        if (b === SLIP_END) {
          if (this.rxBuffer.length) {
            const frame = slipDecode(this.rxBuffer);
            this.queue = this.queue.then(() => this.onFrame(frame)).catch(() => {});
          }
          this.rxBuffer = [];
        } else {
          this.rxBuffer.push(b);
        }
      }
    }

    u32(data, offset) {
      return new DataView(data.buffer, data.byteOffset).getUint32(offset, true);
    }

    // ---- command handling ----

    async onFrame(frame) {
      if (this.dropped) return;
      if (frame.length < 8 || frame[0] !== 0) {
        // A 4-byte acknowledgement from the host during a flash read.
        if (this.reading && frame.length === 4) this.streamNext();
        return;
      }
      const op = frame[1];
      const size = frame[2] | (frame[3] << 8);
      const data = frame.subarray(8, 8 + size);
      switch (op) {
        case OP.SYNC:
          for (let i = 0; i < 8; i++) this.reply(op, this.stub ? 0 : ROM_SYNC_VALUE);
          break;
        case OP.GET_SECURITY_INFO: {
          const info = new Uint8Array(20);
          new DataView(info.buffer).setUint32(12, this.chipId, true);
          this.reply(op, 0, info);
          break;
        }
        case OP.READ_REG:
          this.reply(op, this.readReg(this.u32(data, 0)));
          break;
        case OP.WRITE_REG:
          this.regs.set(this.u32(data, 0), this.u32(data, 4));
          this.reply(op, 0);
          break;
        case OP.MEM_END:
          this.reply(op, 0);
          this.stub = true;
          this.send(new TextEncoder().encode("OHAI"));
          break;
        case OP.FLASH_BEGIN:
        case OP.FLASH_DEFL_BEGIN:
          this.beginWrite(op, data);
          if (!this.holdReply(op, this.eraseHold, this.session.offset, "erase-held")) {
            this.reply(op, 0);
          }
          break;
        case OP.FLASH_DATA:
        case OP.FLASH_DEFL_DATA:
          this.writeBlock(op, data);
          break;
        case OP.FLASH_END:
        case OP.FLASH_DEFL_END:
          await this.endWrite();
          this.reply(op, 0);
          break;
        case OP.SPI_FLASH_MD5:
          this.flashMd5(data);
          break;
        case OP.READ_FLASH:
          this.startRead(data);
          break;
        default:
          this.reply(op, 0);
      }
    }

    readReg(address) {
      if (address === REG_MAC0) {
        const m = this.mac;
        return ((m[2] << 24) | (m[3] << 16) | (m[4] << 8) | m[5]) >>> 0;
      }
      if (address === REG_MAC1) return ((this.mac[0] << 8) | this.mac[1]) >>> 0;
      if (address === REG_SPI_W0) {
        const capacity = Math.round(Math.log2(this.flashMb * MIB));
        return ((capacity << 16) | 0x40ef) >>> 0;
      }
      // The SPI command register reads back 0 once a command has finished.
      if (address === REG_SPI_CMD) return 0;
      return this.regs.get(address) ?? 0;
    }

    beginWrite(op, data) {
      this.session = {
        compressed: op === OP.FLASH_DEFL_BEGIN,
        size: this.u32(data, 0),
        blockSize: this.u32(data, 8),
        offset: this.u32(data, 12),
        chunks: [],
        sequence: 0,
      };
      if (!this.session.compressed) {
        this.flash.fill(0xff, this.session.offset, this.session.offset + this.session.size);
      }
    }

    writeBlock(op, data) {
      const session = this.session;
      const length = this.u32(data, 0);
      const payload = data.subarray(16, 16 + length);
      this.flashPayloadBytes += length;
      if (this.dropAfter !== null && this.flashPayloadBytes > this.dropAfter) {
        this.dropLink("flash write");
        return;
      }
      const during = this.dropDuring;
      if (during && session.offset === during.address) {
        during.seen += length;
        if (during.seen > during.bytes) {
          this.dropLink("flash write at " + during.address);
          return;
        }
      }
      if (session.compressed) {
        session.chunks.push(Uint8Array.from(payload));
      } else {
        const at = session.offset + session.sequence * session.blockSize;
        this.flash.set(payload.subarray(0, Math.max(0, this.flash.length - at)), at);
        session.sequence++;
      }
      const hold = this.pause;
      if (hold && !hold.fired && session.offset === hold.address) {
        hold.seen += length;
        if (hold.seen > hold.bytes && this.holdReply(op, hold, session.offset, "paused")) return;
      }
      this.reply(op, 0);
    }

    // Withholds the reply to `op` when `hook` is armed for `address`: the host
    // then waits, and the reply goes out on release. Only a reply is delayed;
    // what the chip stores is never touched. Returns whether it was withheld.
    holdReply(op, hook, address, eventType) {
      if (!hook || hook.fired || hook.address !== address) return false;
      hook.fired = true;
      this.held = { op, hook };
      this.events.push({ type: eventType, address });
      return true;
    }

    // Sends the withheld reply, if any, through the normal reply path.
    release(eventType) {
      const held = this.held;
      if (!held) return;
      this.held = null;
      this.events.push({ type: eventType, address: held.hook.address });
      this.reply(held.op, 0);
    }

    async endWrite() {
      const session = this.session;
      this.session = null;
      if (!session) return;
      if (session.compressed) {
        const raw = await inflate(session.chunks);
        this.flash.fill(0xff, session.offset, session.offset + session.size);
        this.flash.set(raw.subarray(0, session.size), session.offset);
        this.writes.push([session.offset, raw.length]);
      } else {
        this.writes.push([session.offset, session.size]);
      }
    }

    // The stub's flash digest: request data is address, size, 0, 0 and the
    // response data is the 16 raw MD5 bytes of that flash range. A range
    // registered with flipDigest answers that many times with a digest that
    // differs from the flash's real one, the way a flash that did not take the
    // written bytes would; the stored bytes are never touched.
    flashMd5(data) {
      this.md5Commands++;
      if (this.dropAtVerify !== null && this.md5Commands === this.dropAtVerify) {
        this.dropLink("flash digest");
        return;
      }
      if (this.failVerify > 0) {
        this.failVerify--;
        // Status bytes 1, 5: the stub's "command failed" answer.
        this.reply(OP.SPI_FLASH_MD5, 0, new Uint8Array(16), [1, 5]);
        return;
      }
      const address = this.u32(data, 0);
      const digest = md5(this.flash.subarray(address, address + this.u32(data, 4)));
      const flips = this.flips.get(address) || 0;
      if (flips > 0) {
        this.flips.set(address, flips - 1);
        digest[0] ^= 0xff;
      }
      this.reply(OP.SPI_FLASH_MD5, 0, digest);
    }

    // A flash read, which the page's verification no longer uses: counted so a
    // test can prove none is sent.
    startRead(data) {
      this.readCommands++;
      const address = this.u32(data, 0);
      this.reading = {
        address, size: this.u32(data, 4), blockSize: this.u32(data, 12), sent: 0,
      };
      this.reply(OP.READ_FLASH, 0);
      this.streamNext();
    }

    streamNext() {
      const read = this.reading;
      if (!read) return;
      if (read.sent >= read.size) {
        // The stub ends a read with an MD5 of the data; the host never checks it.
        this.send(new Uint8Array(16));
        this.reading = null;
        return;
      }
      const count = Math.min(read.blockSize, read.size - read.sent);
      const from = read.address + read.sent;
      const chunk = Uint8Array.from(this.flash.subarray(from, from + count));
      read.sent += count;
      this.send(chunk);
    }

    // ---- failure injection and recording ----

    dropLink(reason) {
      this.dropped = true;
      this.events.push({ type: "link-dropped", reason, flashPayloadBytes: this.flashPayloadBytes });
      if (this.out) {
        try {
          this.out.error(new DOMException("The device has been lost.", "NetworkError"));
        } catch (_ignored) {
          // The stream was already closed or errored.
        }
      }
    }

    // ---- the console of a restarted chip ----
    //
    // playConsole arms one script. It starts when the chip is next restarted
    // into its application, and times are milliseconds after that restart on the
    // page's clock. Nothing is scheduled until a port is opened, so lines that
    // were due before the open are lost, as on the real device. Within the
    // script an open takes openDelayMs to settle, the port cannot be opened
    // for gapMs (the chip re-enumerating) and,
    // between lostAtMs and backAtMs, the device is absent. With replacePort the
    // port object held before the loss never opens again and a new object is
    // listed once the device is back.

    clearConsole() {
      this.script = null;
      this.queued = [];
      this.runCount = 0;
      this.run = null;
      this.consoleStream = null;
      this.consoleLog = { runResetAt: null, delivered: 0, events: [] };
    }

    playConsole(script) {
      this.clearConsole();
      this.script = this.buildScript(script);
    }

    // Another script for a later restart into the application: the first
    // restart uses the script armed by playConsole, each next one the next
    // queued script (a restart after the queue ran out keeps the last).
    queueConsole(script) {
      this.queued.push(this.buildScript(script));
    }

    buildScript(script) {
      return {
        gapMs: script.gapMs || 0,
        openDelayMs: script.openDelayMs || 0,
        chunkBytes: script.chunkBytes || 0,
        lostAtMs: script.lostAtMs ?? null,
        backAtMs: script.backAtMs ?? null,
        replacePort: Boolean(script.replacePort),
        entries: (script.entries || []).map((entry) => ({
          atMs: entry.atMs,
          bytes: entry.bytes !== undefined
            ? Uint8Array.from(entry.bytes) : new TextEncoder().encode(entry.text),
        })),
        repeat: script.repeat ? {
          fromMs: script.repeat.fromMs || 0,
          everyMs: script.repeat.everyMs,
          bytes: new TextEncoder().encode(script.repeat.text),
        } : null,
      };
    }

    // The address of the board on the cable changes while the flash, the port
    // and every record stay: another frame plugged in where the first was.
    swapAddress(mac) {
      this.mac = parseMac(mac);
    }

    noteReset(kind) {
      this.consoleStream = null;
      if (kind === "run" && this.runCount > 0 && this.queued.length) {
        this.script = this.queued.shift();
      }
      if (kind === "run") this.runCount += 1;
      if (kind === "run" && this.script) {
        this.run = { startedAt: Date.now() };
        this.consoleLog.runResetAt = this.run.startedAt;
      } else {
        this.run = null;
      }
    }

    sinceRun() {
      return Date.now() - this.run.startedAt;
    }

    logConsole(type, port, detail) {
      if (!this.run) return;
      this.consoleLog.events.push({ type, port: port.id, at: this.sinceRun(), detail: detail ?? null });
    }

    deviceAbsent() {
      const script = this.script;
      if (!script || !this.run || script.lostAtMs === null) return false;
      const t = this.sinceRun();
      return t >= script.lostAtMs && (script.backAtMs === null || t < script.backAtMs);
    }

    openFailure(port) {
      if (!this.run || port.lookalike) return null;
      if (this.sinceRun() < this.script.gapMs) return "the chip is re-enumerating";
      if (this.deviceAbsent()) return "the device is absent";
      const retired = this.script.replacePort && this.script.lostAtMs !== null
        && this.sinceRun() >= this.script.lostAtMs;
      if (retired && port.id === 0) return "this port object is stale";
      return null;
    }

    listedPorts() {
      if (this.deviceAbsent()) return [];
      const swapped = this.run && this.script.replacePort && this.script.lostAtMs !== null
        && this.sinceRun() >= this.script.lostAtMs;
      if (swapped && !this.replacement) this.replacement = new FakeSerialPort(this, 1, false);
      return [swapped ? this.replacement : this.primary, ...this.lookalikes];
    }

    addLookalike() {
      this.lookalikes.push(new FakeSerialPort(this, 2 + this.lookalikes.length, true));
    }

    // Called by a port that has just opened: schedule what is still to come.
    consoleOpened(port, controller) {
      if (!this.run || port.lookalike) return;
      const stream = { port, controller };
      this.consoleStream = stream;
      const script = this.script;
      const now = this.sinceRun();
      for (const entry of script.entries) {
        if (entry.atMs >= now) setTimeout(() => this.deliver(stream, entry.bytes), entry.atMs - now);
      }
      if (script.repeat) this.scheduleRepeat(stream, script.repeat, now);
      if (script.lostAtMs !== null && script.lostAtMs > now) {
        setTimeout(() => this.loseDevice(stream), script.lostAtMs - now);
      }
    }

    scheduleRepeat(stream, repeat, now) {
      const every = repeat.everyMs;
      const first = now <= repeat.fromMs
        ? repeat.fromMs : repeat.fromMs + Math.ceil((now - repeat.fromMs) / every) * every;
      const fire = () => {
        if (this.consoleStream !== stream) return;
        this.deliver(stream, repeat.bytes);
        setTimeout(fire, every);
      };
      setTimeout(fire, first - now);
    }

    // The bytes reach the page only while this is still the open stream, the
    // device is present and the page has released DTR and RTS.
    deliver(stream, bytes) {
      if (this.consoleStream !== stream || this.deviceAbsent() || !stream.port.linesReleased()) return;
      const size = this.script.chunkBytes || bytes.length;
      for (let at = 0; at < bytes.length; at += size) {
        try {
          stream.controller.enqueue(Uint8Array.from(bytes.subarray(at, at + size)));
        } catch (_ignored) {
          return;
        }
      }
      this.consoleLog.delivered += bytes.length;
    }

    loseDevice(stream) {
      if (this.consoleStream !== stream) return;
      this.logConsole("lost", stream.port);
      try {
        stream.controller.error(new DOMException("The device has been lost.", "NetworkError"));
      } catch (_ignored) {
        // The stream was already closed or errored.
      }
    }

    // The cable is plugged in again: a working link and a chip waiting in its
    // ROM loader, with the flash and every record exactly as they were.
    reconnect() {
      this.dropped = false;
      this.dropAfter = null;
      this.dropDuring = null;
      this.dropAtVerify = null;
      this.pause = null;
      this.eraseHold = null;
      this.held = null;
      this.stub = false;
      this.session = null;
      this.reading = null;
      this.rxBuffer = [];
      this.queue = Promise.resolve();
      this.out = null;
      this.state = { dtr: false, rts: false };
      this.ioZeroArmed = false;
      this.clearConsole();
      this.lookalikes = [];
      this.replacement = null;
      this.events.push({ type: "reconnected" });
    }

    recordSignals(change) {
      const before = { ...this.state };
      if (change.dataTerminalReady !== undefined) this.state.dtr = change.dataTerminalReady;
      if (change.requestToSend !== undefined) this.state.rts = change.requestToSend;
      this.signals.push({ ...change });
      if (this.state.dtr && !this.state.rts) this.ioZeroArmed = true;
      if (before.rts && !this.state.rts) {
        // EN released: the chip restarts, into the ROM loader when IO0 was held low.
        const kind = this.ioZeroArmed ? "download" : "run";
        this.resets.push({ kind });
        this.noteReset(kind);
        this.ioZeroArmed = false;
      } else if (this.stub && change.requestToSend === false) {
        // The library's hard reset is a single RTS release while its stub runs:
        // the chip leaves the loader and starts the application it holds.
        this.resets.push({ kind: "run" });
        this.noteReset("run");
        this.stub = false;
      }
    }

    snapshot() {
      return {
        mac: this.mac.map((b) => b.toString(16).padStart(2, "0")).join(":"),
        chipId: this.chipId,
        flashMb: this.flashMb,
        stub: this.stub,
        writes: this.writes,
        signals: this.signals,
        resets: this.resets,
        events: this.events,
        readCommands: this.readCommands,
        md5Commands: this.md5Commands,
        flashPayloadBytes: this.flashPayloadBytes,
        console: {
          runResetAt: this.consoleLog.runResetAt,
          delivered: this.consoleLog.delivered,
          events: this.consoleLog.events.map((event) => ({ ...event })),
        },
      };
    }
  }

  class FakeSerialPort {
    constructor(chip, id = 0, lookalike = false) {
      this.chip = chip;
      this.id = id;
      this.lookalike = lookalike;
      this.readable = null;
      this.writable = null;
      this.dtrLow = false;
      this.rtsLow = false;
    }

    getInfo() {
      return { usbVendorId: 0x303a, usbProductId: 0x1001 };
    }

    // A port opened with DTR or RTS still asserted yields no console bytes.
    linesReleased() {
      return this.dtrLow && this.rtsLow;
    }

    async open() {
      const chip = this.chip;
      // A first port object whose open never settles (the browser neither opens nor refuses it).
      if (chip.stalled && this.id === 0) await new Promise(() => {});
      const failure = chip.openFailure(this);
      const delay = chip.run && !this.lookalike ? chip.script.openDelayMs : 0;
      if (delay) await new Promise((settle) => setTimeout(settle, delay));
      if (failure) {
        chip.logConsole("reject", this, failure);
        throw new DOMException("Failed to open serial port: " + failure + ".", "NetworkError");
      }
      if (this.readable) throw new DOMException("The port is already open.", "InvalidStateError");
      this.dtrLow = false;
      this.rtsLow = false;
      let controller = null;
      const own = !this.lookalike;
      const port = this;
      this.readable = new ReadableStream({
        start(started) {
          controller = started;
          if (own) chip.out = started;
        },
        cancel() {
          chip.logConsole("cancel", port);
        },
      });
      this.writable = new WritableStream({
        write(chunk) {
          if (chip.dropped) throw new DOMException("The device has been lost.", "NetworkError");
          chip.onHost(chunk);
        },
      });
      chip.logConsole("open", this);
      chip.consoleOpened(this, controller);
    }

    async close() {
      const stream = this.chip.consoleStream;
      if (stream && stream.port === this) {
        // A real port refuses to close while a reader still holds its stream.
        if (this.readable && this.readable.locked) {
          throw new DOMException("The port's readable stream is locked.", "InvalidStateError");
        }
        this.chip.consoleStream = null;
      }
      this.chip.logConsole("close", this);
      this.readable = null;
      this.writable = null;
    }

    async setSignals(change) {
      if (change.dataTerminalReady !== undefined) this.dtrLow = !change.dataTerminalReady;
      if (change.requestToSend !== undefined) this.rtsLow = !change.requestToSend;
      this.chip.logConsole("signals", this, { ...change });
      this.chip.recordSignals(change);
    }
  }

  const chip = new FakeChip(window.__fakeChipOptions || {});
  const port = new FakeSerialPort(chip);
  chip.primary = port;

  window.__fakeChip = {
    configure: (options) => chip.configure(options),
    reset: () => chip.reset(),
    prefill: (address, bytes) => chip.flash.set(toBytes(bytes), address),
    dropLinkAfter: (bytes) => { chip.dropAfter = bytes; },
    dropLinkDuring: (address, bytes = 0) => { chip.dropDuring = { address, bytes, seen: 0 }; },
    dropLinkAtVerify: (count) => { chip.dropAtVerify = count; },
    failVerifyCommand: (times = 1) => { chip.failVerify = times; },
    reconnect: () => chip.reconnect(),
    playConsole: (script) => chip.playConsole(script),
    queueConsole: (script) => chip.queueConsole(script),
    swapAddress: (mac) => chip.swapAddress(mac),
    chooseFrom: (mode) => { chip.chooser = mode; },
    stallOpen: (on) => { chip.stalled = on; },
    addLookalike: () => chip.addLookalike(),
    flipDigest: (address, times = 1) => { chip.flips.set(address, times); },
    pauseWrite: (address, afterBytes = 0) => {
      chip.pause = { address, bytes: afterBytes, seen: 0, fired: false };
    },
    resumeWrite: () => chip.release("resumed"),
    holdErase: (address) => { chip.eraseHold = { address, fired: false }; },
    releaseErase: () => chip.release("erase-released"),
    readFlashBase64: (offset, length) => toBase64(chip.flash.subarray(offset, offset + length)),
    snapshot: () => chip.snapshot(),
  };

  Object.defineProperty(navigator, "serial", {
    configurable: true,
    value: {
      requestPort: async () => {
        // "listed": the chooser offers what is plugged in now, or is cancelled;
        // "never": the dialog stays open and never answers.
        if (chip.chooser === "never") return new Promise(() => {});
        if (chip.chooser !== "listed") return port;
        const listed = chip.listedPorts();
        if (!listed.length) throw new DOMException("No port selected by the user.", "NotFoundError");
        return listed[0];
      },
      getPorts: async () => chip.listedPorts(),
    },
  });
})();
