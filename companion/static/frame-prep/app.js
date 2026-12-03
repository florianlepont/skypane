/*
 * SkyPane companion - frame-prep/app.js.
 *
 * The Prepare a frame page. In order: load the manifest and the files of the
 * chosen release, check each SHA-256 and the signing key of the app image; on
 * a click, ask for the USB port and read the chip's address, family and flash
 * size (nothing is written) and refuse a board that is not the chosen type;
 * ask the server whether that chip may be prepared; show the address; on the
 * second click make the enrolment secret, write the frame, read every region
 * back, and only then register the frame with the SHA-256 of the secret.
 * Every way out of a preparation, success or not, resets the chip, closes the
 * port and drops the secret.
 *
 * The secret and the image that holds it live in function scope only: not in
 * the DOM, a data attribute, storage, history, an address, a header or a log
 * line. The terminal of the flasher library receives progress lines for the
 * "Technical details" area and never a written byte.
 */
import * as flasher from "/static/frame-prep/flasher.js";
import * as plan from "/static/frame-prep/plan.js";
import { buildSecretImage, newSecretHex, sha256Hex } from "/static/frame-prep/nvs-image.js";

const MAX_LOG_LINES = 200;
const CANCELLED_PORT = "NotFoundError";

class StepError extends Error {
  constructor(step, region) {
    super(step);
    this.step = step;
    this.region = region || "";
  }
}

function elements() {
  const byId = (id) => document.getElementById(id);
  return {
    mount: byId("prepare"),
    type: byId("prepare-type"),
    release: byId("prepare-release"),
    typeName: byId("prepare-type-name"),
    note: byId("prepare-note"),
    connect: byId("prepare-connect"),
    go: byId("prepare-go"),
    addressRow: byId("prepare-address-row"),
    address: byId("prepare-address"),
    alert: byId("prepare-alert"),
    status: byId("prepare-status"),
    log: byId("prepare-log"),
    csrf: document.querySelector('input[name="csrf_token"]'),
  };
}

/** What the page knows between the clicks: the loaded files and the chip. */
function newSession() {
  return { manifest: null, files: null, ready: null, loadToken: 0 };
}

function start() {
  const ui = elements();
  if (!ui.mount) return;
  const config = JSON.parse(ui.mount.dataset.prepare);
  const texts = config.texts;
  const session = newSession();
  const lines = [];

  const setState = (state, step) => {
    ui.mount.dataset.state = state;
    if (step) ui.mount.dataset.step = step;
    else delete ui.mount.dataset.step;
  };
  const setStatus = (text) => {
    ui.status.textContent = text;
  };
  const clearAlert = () => {
    ui.alert.hidden = true;
    ui.alert.textContent = "";
  };
  const showAlert = (text) => {
    ui.alert.textContent = text;
    ui.alert.hidden = false;
  };
  const log = (line) => {
    lines.push(line);
    if (lines.length > MAX_LOG_LINES) lines.shift();
    ui.log.textContent = lines.join("\n");
  };
  const setBusy = (busy) => {
    ui.connect.disabled = busy || !session.files;
    ui.go.disabled = busy || !session.ready;
    ui.type.disabled = busy;
    ui.release.disabled = busy;
    ui.note.disabled = busy;
  };
  const hideAddress = () => {
    ui.addressRow.hidden = true;
    ui.address.textContent = "";
  };

  async function post(url, fields) {
    const body = new URLSearchParams(fields);
    body.set("csrf_token", ui.csrf ? ui.csrf.value : "");
    const response = await fetch(url, {
      method: "POST",
      body,
      credentials: "same-origin",
      cache: "no-store",
    });
    if (!response.ok) throw new Error("request failed");
    return response.json();
  }

  async function fetchBytes(url) {
    const response = await fetch(url, { credentials: "same-origin", cache: "no-store" });
    if (!response.ok) throw new Error("request failed");
    return new Uint8Array(await response.arrayBuffer());
  }

  async function loadFiles(hardwareType, release) {
    const query = new URLSearchParams({ type: hardwareType, release });
    const manifestResponse = await fetch(config.manifestUrl + "?" + query, {
      credentials: "same-origin",
      cache: "no-store",
    });
    if (!manifestResponse.ok) throw new Error("manifest");
    const manifest = await manifestResponse.json();
    const files = {};
    for (const file of manifest.files) {
      files[file.name] = await fetchBytes(config.filesPrefix + file.sha256 + config.filesSuffix);
    }
    if (!(await plan.verifyDownloads(manifest, files)).ok) throw new StepError("download");
    if (!(await plan.checkSignature(files.app)).ok) throw new StepError("signature");
    return { manifest, files };
  }

  async function loadRelease() {
    session.loadToken += 1;
    const token = session.loadToken;
    session.manifest = null;
    session.files = null;
    session.ready = null;
    hideAddress();
    clearAlert();
    setState("loading");
    setStatus(texts.loading);
    setBusy(false);
    ui.connect.disabled = true;
    try {
      const loaded = await loadFiles(ui.type.value, ui.release.value);
      if (token !== session.loadToken) return;
      session.manifest = loaded.manifest;
      session.files = loaded.files;
      setState("idle");
      setStatus(texts.ready_to_connect);
    } catch (error) {
      if (token !== session.loadToken) return;
      fail(error instanceof StepError ? error : new StepError("download"));
    }
    setBusy(false);
  }

  function fail(error) {
    setState("failed", error.step);
    setStatus("");
    const text = texts["failed_" + error.step] || texts.failed_write;
    showAlert(text.replace("%s", error.region || "?"));
    session.ready = null;
    hideAddress();
    setBusy(false);
  }

  async function step(name, work) {
    try {
      return await work();
    } catch (_error) {
      throw new StepError(name);
    }
  }

  async function chooseFrame() {
    clearAlert();
    hideAddress();
    session.ready = null;
    let port;
    try {
      setBusy(true);
      port = await navigator.serial.requestPort();
    } catch (error) {
      if (error && error.name === CANCELLED_PORT) {
        setState("idle");
        setBusy(false);
        return;
      }
      throw new StepError("connect");
    }
    try {
      await readAndCheck(port);
    } catch (error) {
      await flasher.finish();
      throw error;
    }
  }

  /** Read the chip, refuse a board that is not the chosen type, ask the server. */
  async function readAndCheck(port) {
    setState("connecting");
    setStatus(texts.connecting);
    const chip = await step("connect", () => flasher.connect(port, { onLine: log }));
    const board = plan.checkBoard(session.manifest.chip, chip);
    if (!board.ok) {
      await flasher.finish();
      setState("refused", "board");
      setStatus("");
      showAlert(texts["refused_" + board.code]);
      setBusy(false);
      return;
    }
    setState("checking");
    setStatus(texts.checking);
    const answer = await step("check", () => post(config.checkUrl, {
      mac: chip.mac,
      hardware_type: ui.type.value,
      release: ui.release.value,
    }));
    await settleVerdict(answer, chip);
  }

  async function settleVerdict(answer, chip) {
    const refusal = texts["refused_" + answer.verdict];
    if (answer.verdict !== "new") {
      await flasher.finish();
      if (!refusal) throw new StepError("check");
      setState("refused");
      setStatus("");
      showAlert(refusal);
      setBusy(false);
      return;
    }
    if (!answer.api_base) {
      await flasher.finish();
      setState("refused");
      setStatus("");
      showAlert(texts.address_not_set);
      setBusy(false);
      return;
    }
    session.ready = { mac: chip.mac, apiBase: answer.api_base };
    ui.address.textContent = chip.mac;
    ui.addressRow.hidden = false;
    setState("ready");
    setStatus(texts.ready);
    setBusy(false);
  }

  async function writeAndVerify(regions) {
    const wording = { writing: texts.writing, verifying: texts.verifying };
    const onStage = (stage) => {
      setState(stage);
      setStatus(wording[stage]);
    };
    try {
      await flasher.writeVerified(regions, { onStage });
    } catch (error) {
      const verify = error && error.step === "verify";
      throw new StepError(verify ? "verify" : "write", verify ? error.region : "");
    }
  }

  async function prepareFrame() {
    clearAlert();
    setBusy(true);
    const target = session.ready;
    let secret = newSecretHex();
    let image = null;
    let regions = null;
    let failure = null;
    try {
      image = buildSecretImage(
        { secret, apiBase: target.apiBase },
        session.manifest.regions.secret.size,
      );
      const secretHash = await sha256Hex(secret);
      const built = plan.buildWritePlan(session.manifest, session.files, image);
      if (!built.ok) throw new StepError("plan");
      regions = built.regions;
      await writeAndVerify(regions);
      setState("registering");
      setStatus(texts.registering);
      const fields = {
        mac: target.mac,
        hardware_type: ui.type.value,
        release: ui.release.value,
        secret_sha256: secretHash,
      };
      const note = ui.note.value.trim();
      if (note) fields.note = note;
      await step("commit", () => post(config.commitUrl, fields));
    } catch (error) {
      failure = error instanceof StepError ? error : new StepError("write");
    } finally {
      secret = null;
      image = null;
      regions = null;
      session.ready = null;
      await flasher.finish();
    }
    if (failure) {
      fail(failure);
      return;
    }
    hideAddress();
    setState("done");
    setStatus(texts.done);
    setBusy(false);
  }

  const guarded = (work) => async () => {
    try {
      await work();
    } catch (error) {
      fail(error instanceof StepError ? error : new StepError("connect"));
    }
  };

  function showType() {
    let first = null;
    for (const option of ui.release.options) {
      const match = option.dataset.type === ui.type.value;
      option.hidden = !match;
      option.disabled = !match;
      if (match && first === null) first = option;
    }
    if (first) ui.release.value = first.value;
    const chosen = ui.type.selectedOptions[0];
    if (chosen) ui.typeName.textContent = chosen.dataset.name;
  }

  ui.type.addEventListener("change", () => {
    showType();
    loadRelease();
  });
  ui.release.addEventListener("change", loadRelease);
  ui.connect.addEventListener("click", guarded(chooseFrame));
  ui.go.addEventListener("click", prepareFrame);
  window.addEventListener("pagehide", () => {
    session.ready = null;
    flasher.finish();
  });
  showType();
  loadRelease();
}

start();
