/*
 * SkyPane companion - frame-prep/app.js.
 *
 * The Prepare a frame page and the Reset a frame page, which share this state
 * machine (the mount's data-intent is "reset" on the second). In order: load the manifest and the files of the
 * chosen release, check each SHA-256 and the signing key of the app image; on
 * a click, ask for the USB port and read the chip's address, family and flash
 * size (nothing is written) and refuse a board that is not the chosen type;
 * ask the server whether that chip may be prepared; show the address; on the
 * second click make the enrolment secret, write the frame, read every region
 * back, and only then register the frame with the SHA-256 of the secret.
 * A reset differs in three places only: the page may be opened with the type,
 * the release and the expected address of the frame in its URL fragment (read
 * once, never sent, then removed from the address bar), the chip's address
 * must equal the expected one before the server is asked, and nothing is
 * written until the administrator has typed the chip's address back.
 * Every way out of a preparation, success or not, resets the chip, closes the
 * port and drops the secret. Once the frame is registered the page shows its
 * label link and polls the first-contact status of its label id.
 *
 * The page keeps one small model (state, whether Continue was pressed, failed
 * step, alert, status, address, busy) and `render()` derives everything
 * visible from it: the one open step (marked `aria-current="step"`), the steps
 * before it collapsed to one line, the steps after it not shown, the enabled
 * controls, where the alert sits. A browser with no Web Serial is told so and
 * nothing else is attempted.
 *
 * The secret and the image that holds it live in function scope only: not in
 * the DOM, a data attribute, storage, history, an address, a header or a log
 * line. The terminal of the flasher library receives progress lines for the
 * "Details for support" area and never a written byte. Status and label requests
 * carry only the random label id.
 */
import * as flasher from "/static/frame-prep/flasher.js";
import * as plan from "/static/frame-prep/plan.js";
import { buildSecretImage, newSecretHex, sha256Hex } from "/static/frame-prep/nvs-image.js";

const MAX_LOG_LINES = 200;
const MAX_CHIP_NAME = 80;
const CANCELLED_PORT = "NotFoundError";
const STEP_ORDER = ["type", "port", "check"];
// Where a failure is shown: a step not listed here is the last one.
const STEP_OF_FAILURE = { download: "type", signature: "type", connect: "port", check: "port" };
const POLL_INTERVAL_MS = 5000;
const POLL_GIVE_UP_MS = 600000;
const LABEL_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const WAIT_SECONDS = /^[0-9]{1,6}$/;
const ADDRESS = /^[0-9a-f]{2}([:-]?[0-9a-f]{2}){5}$/i;
const RESETTABLE = new Set(["pending", "registered"]);

/** An address without its case, spaces, colons and hyphens, so that what is
 * typed and what the chip reports compare the same. */
function normalizeAddress(text) {
  return String(text).toLowerCase().replace(/[\s:-]/g, "");
}

class StepError extends Error {
  constructor(step, region, cause) {
    super(step);
    this.step = step;
    this.region = region || "";
    this.status = (cause && cause.status) || 0;
    this.wait = (cause && cause.wait) || "";
  }
}

class HttpError extends Error {
  constructor(status, retryAfter) {
    super("request failed");
    this.status = status;
    this.wait = WAIT_SECONDS.test(retryAfter || "") ? String(parseInt(retryAfter, 10)) : "";
  }
}

/** `text` with its %s replaced by `value`, taken literally. */
function fill(text, value) {
  return text.replace("%s", () => value);
}

function elements() {
  const byId = (id) => document.getElementById(id);
  const steps = {};
  const bodies = {};
  for (const name of STEP_ORDER) {
    steps[name] = document.querySelector('[data-prepare-step="' + name + '"]');
    bodies[name] = steps[name].querySelector(".prepare-step__body");
  }
  return {
    mount: byId("prepare"),
    steps,
    bodies,
    type: byId("prepare-type"),
    release: byId("prepare-release"),
    recommended: byId("prepare-recommended"),
    summary: byId("prepare-summary-type"),
    typeName: byId("prepare-type-name"),
    chip: byId("prepare-chip"),
    facts: byId("prepare-facts"),
    note: byId("prepare-note"),
    next: byId("prepare-continue"),
    connect: byId("prepare-connect"),
    go: byId("prepare-go"),
    retry: byId("prepare-retry"),
    startOver: byId("prepare-start-over"),
    another: byId("prepare-another"),
    details: byId("prepare-details"),
    addressRow: byId("prepare-address-row"),
    address: byId("prepare-address"),
    expectedRow: byId("prepare-expected-row"),
    expected: byId("prepare-expected"),
    confirm: byId("prepare-confirm"),
    alert: byId("prepare-alert"),
    status: byId("prepare-status"),
    log: byId("prepare-log"),
    done: byId("prepare-done"),
    donePack: byId("prepare-done-pack"),
    doneNote: byId("prepare-done-note"),
    labelLink: byId("prepare-label-link"),
    contact: byId("prepare-contact"),
    contactHint: byId("prepare-contact-hint"),
    csrf: document.querySelector('input[name="csrf_token"]'),
  };
}

/** What the page knows about the chosen release between the clicks. */
function newSession() {
  return { manifest: null, files: null, loadToken: 0 };
}

/** What the page knows about one frame: the chip that was read and the
 * server's verdict on it. Every frame gets a new one and the old one is
 * dropped, so no address, verdict or label of one frame reaches the next. */
function newRun() {
  return { ready: null };
}

/** The step that is open for a page state: step 1 until Continue is pressed
 * (and while the release loads, or cannot), then the step the state belongs to. */
function activeStep(model) {
  const { state, failStep } = model;
  if (!model.started || state === "unsupported" || state === "loading") return "type";
  if (state === "failed") return STEP_OF_FAILURE[failStep] || "check";
  if (state === "refused") return failStep === "board" ? "port" : "check";
  if (state === "idle" || state === "connecting" || state === "checking") return "port";
  return "check";
}

/** How each step is shown: "current" (open), "done" (one line) or "later" (not
 * shown). A finished frame collapses the first two and leaves the rest to the
 * finished panel. */
function stepStates(model) {
  if (model.state === "done") return { type: "done", port: "done", check: "later" };
  const index = STEP_ORDER.indexOf(activeStep(model));
  const states = {};
  STEP_ORDER.forEach((name, position) => {
    states[name] = position < index ? "done" : position === index ? "current" : "later";
  });
  return states;
}

/** True for a state that ends a frame without registering it, at step 3. */
function failedAtCheck(model) {
  const { state } = model;
  return (state === "failed" || state === "refused") && activeStep(model) === "check";
}

function start() {
  const ui = elements();
  if (!ui.mount) return;
  const config = JSON.parse(ui.mount.dataset.prepare);
  const texts = config.texts;
  const reset = ui.mount.dataset.intent === "reset";
  const session = newSession();
  let run = newRun();
  const prefill = { address: "" };
  const lines = [];
  const model = {
    state: "loading", started: false, failStep: "", alert: "", alertTitle: "", alertLink: "",
    status: "", address: "", chipName: "", busy: false,
  };
  const alertHome = { parent: ui.alert.parentNode, next: ui.alert.nextSibling };
  const contact = {
    generation: 0, timer: null, started: 0, active: false, inFlight: false, listState: null,
    labelId: "", notYet: ui.contact.textContent,
  };

  function placeAlert(step) {
    if (step === "check") {
      if (ui.alert.parentNode !== alertHome.parent) {
        alertHome.parent.insertBefore(ui.alert, alertHome.next);
      }
    } else if (ui.alert.parentNode !== ui.bodies[step]) {
      ui.bodies[step].appendChild(ui.alert);
    }
  }

  /** The line a finished first step collapses to: the type and the release. */
  function summaryText() {
    const chosen = ui.type.selectedOptions[0];
    return (chosen ? chosen.dataset.name : "") + " \u00b7 " + ui.release.value;
  }

  /** Everything visible, as a function of the model and the session. */
  function render() {
    const unsupported = model.state === "unsupported";
    const states = stepStates(model);
    for (const name of STEP_ORDER) {
      if (states[name] === "current") ui.steps[name].setAttribute("aria-current", "step");
      else ui.steps[name].removeAttribute("aria-current");
      ui.steps[name].dataset.reached = String(states[name] !== "later");
      ui.steps[name].dataset.stepState = states[name];
    }
    ui.mount.dataset.state = model.state;
    if (model.failStep) ui.mount.dataset.step = model.failStep;
    else delete ui.mount.dataset.step;
    placeAlert(activeStep(model));
    paintAlert();
    ui.alert.hidden = !model.alert;
    ui.status.textContent = model.status;
    // The finished panel says what the status line says: keep it for assistive technology only.
    ui.status.classList.toggle("visually-hidden", model.state === "done");
    ui.summary.textContent = summaryText();
    ui.recommended.hidden = !(ui.release.selectedOptions[0]
      && ui.release.selectedOptions[0].hasAttribute("data-recommended"));
    ui.address.textContent = model.address;
    ui.chip.textContent = model.chipName;
    ui.addressRow.hidden = !model.address;
    ui.facts.hidden = !model.address;
    const locked = unsupported || model.busy;
    ui.type.disabled = locked;
    ui.release.disabled = locked;
    if (ui.note) ui.note.disabled = locked;
    ui.next.disabled = locked || !session.files;
    ui.connect.disabled = locked || !session.files;
    ui.go.disabled = locked || !run.ready || (reset && !confirmed());
    if (ui.confirm) ui.confirm.disabled = locked || !run.ready;
    if (ui.expectedRow) ui.expectedRow.hidden = !prefill.address;
    const failed = failedAtCheck(model);
    ui.go.hidden = model.state === "done" || failed;
    ui.retry.disabled = locked;
    ui.retry.hidden = !failed;
    ui.startOver.disabled = locked;
    ui.startOver.hidden = !failed;
    ui.details.hidden = !failed;
    ui.another.disabled = locked;
  }

  /** The alert's words and, when the verdict allows a reset, the link to it. */
  function paintAlert() {
    const key = model.alertTitle + "\n" + model.alert + "\n" + model.alertLink;
    if (ui.alert.dataset.painted === key) return;
    ui.alert.dataset.painted = key;
    ui.alert.textContent = "";
    if (!model.alert) return;
    const line = document.createElement(model.alertTitle ? "p" : "span");
    if (model.alertLink) {
      const link = document.createElement("a");
      link.href = model.alertLink;
      link.textContent = texts.reset_link;
      line.append(model.alert + " ", link);
    } else {
      line.textContent = model.alert;
    }
    if (!model.alertTitle) {
      ui.alert.append(line);
      return;
    }
    const title = document.createElement("p");
    title.className = "field-error pair-alert__title";
    title.textContent = model.alertTitle;
    line.className = "pair-alert__detail";
    ui.alert.append(title, line);
  }

  /** The administrator has typed back the address the chip reported. */
  function confirmed() {
    const typed = ui.confirm ? normalizeAddress(ui.confirm.value) : "";
    return Boolean(run.ready) && typed !== "" && typed === normalizeAddress(run.ready.mac);
  }

  /** A new run: nothing read from a chip, nothing typed, for the next attempt. */
  function dropRun() {
    run = newRun();
    if (ui.confirm) ui.confirm.value = "";
  }

  const show = (patch) => {
    // An alert set without a link or a title has none: both belong to one verdict.
    if ("alert" in patch) {
      if (!("alertLink" in patch)) patch.alertLink = "";
      if (!("alertTitle" in patch)) patch.alertTitle = "";
    }
    Object.assign(model, patch);
    render();
  };
  const log = (line) => {
    lines.push(line);
    if (lines.length > MAX_LOG_LINES) lines.shift();
    ui.log.textContent = lines.join("\n");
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
    if (!response.ok) throw new HttpError(response.status, response.headers.get("Retry-After"));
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
    dropRun();
    show({
      state: "loading", started: false, failStep: "", alert: "", address: "", chipName: "",
      busy: false, status: texts.loading,
    });
    try {
      const loaded = await loadFiles(ui.type.value, ui.release.value);
      if (token !== session.loadToken) return;
      session.manifest = loaded.manifest;
      session.files = loaded.files;
      show({ state: "idle", status: "" });
    } catch (error) {
      if (token !== session.loadToken) return;
      fail(error instanceof StepError ? error : new StepError("download"));
    }
  }

  function failureText(error) {
    if (error.step === "check" && error.status === 503) return texts.failed_check_unavailable;
    if (error.step === "check" && error.status === 429) {
      return error.wait ? fill(texts.failed_throttled, error.wait) : texts.failed_throttled_soon;
    }
    return fill(texts["failed_" + error.step] || texts.failed_write, error.region || "?");
  }

  function fail(error) {
    dropRun();
    show({
      state: "failed", failStep: error.step, alert: failureText(error),
      alertTitle: STEP_OF_FAILURE[error.step] ? "" : texts.failed_title, status: "",
      address: "", chipName: "", busy: false,
    });
  }

  async function step(name, work) {
    try {
      return await work();
    } catch (error) {
      throw new StepError(name, "", error);
    }
  }

  /** Back to step 2 for the next frame: a new run, the terminal, the note, the
   * address, the alert and the finished panel cleared (and the address a reset
   * was opened for, which belonged to the frame just done). Only the hardware type
   * and the release (and the files loaded for them) stay. */
  function beginRun() {
    dropRun();
    // The address the page was opened for belonged to the frame just done.
    prefill.address = "";
    hideDone();
    lines.length = 0;
    ui.log.textContent = "";
    if (ui.note) ui.note.value = "";
    show({
      state: "idle", failStep: "", alert: "", address: "", chipName: "", busy: false,
      status: texts.ready_to_connect,
    });
  }

  /** Back to step 1 with nothing of the last frame kept: the chip, the address,
   * the note, the alert, the terminal and the finished panel are cleared and the
   * release files are loaded and checked again. */
  function startOver() {
    dropRun();
    prefill.address = "";
    hideDone();
    lines.length = 0;
    ui.log.textContent = "";
    if (ui.note) ui.note.value = "";
    show({
      state: "loading", started: false, failStep: "", alert: "", address: "", chipName: "",
      busy: false, status: "",
    });
    loadRelease();
  }

  async function chooseFrame() {
    dropRun();
    show({ alert: "", address: "", chipName: "", failStep: "", busy: true });
    let port;
    try {
      port = await navigator.serial.requestPort();
    } catch (error) {
      if (error && error.name === CANCELLED_PORT) {
        show({ state: "idle", busy: false, status: texts.ready_to_connect });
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
    hideDone();
    show({ state: "connecting", status: texts.connecting });
    const chip = await step("connect", () => flasher.connect(port, { onLine: log }));
    const board = plan.checkBoard(session.manifest.chip, chip);
    if (!board.ok) {
      await flasher.finish();
      show({
        state: "refused", failStep: "board", alert: texts["refused_" + board.code],
        status: "", busy: false,
      });
      return;
    }
    if (reset && prefill.address && normalizeAddress(chip.mac) !== prefill.address) {
      await flasher.finish();
      show({
        state: "refused", failStep: "verdict", alert: texts.refused_prefill_mismatch,
        alertTitle: texts.failed_title, status: "", busy: false,
      });
      return;
    }
    show({ state: "checking", status: texts.checking });
    const answer = await step("check", () => post(config.checkUrl, {
      mac: chip.mac,
      hardware_type: ui.type.value,
      release: ui.release.value,
    }));
    await settleVerdict(answer, chip);
  }

  /** The words for a verdict that does not allow a reset, or "" for one this
   * page does not know. */
  function resetRefusal(answer) {
    if (answer.verdict === "registered") return texts.refused_type_mismatch;
    if (answer.verdict === "pending") return texts.refused_unknown_type;
    return texts["refused_" + answer.verdict] || "";
  }

  /** The link from a refused preparation to the reset page, with the type, the
   * release and the chip's address in its fragment (never sent to the server). */
  function resetLinkFor(answer, chip) {
    if (!config.resetUrl || !answer.reset_allowed || !RESETTABLE.has(answer.verdict)) return "";
    const fragment = new URLSearchParams({
      type: ui.type.value, release: ui.release.value, address: chip.mac,
    });
    return config.resetUrl + "#" + fragment;
  }

  /** What the chip calls itself (the library's description), or its family. */
  function chipName(chip) {
    const named = typeof chip.chip === "string" ? chip.chip.trim() : "";
    return (named || String(chip.family || "")).slice(0, MAX_CHIP_NAME);
  }

  async function settleVerdict(answer, chip) {
    const allowed = reset
      ? answer.reset_allowed === true && RESETTABLE.has(answer.verdict)
      : answer.verdict === "new";
    if (!allowed) {
      await flasher.finish();
      const refusal = reset ? resetRefusal(answer) : texts["refused_" + answer.verdict];
      if (!refusal) throw new StepError("check");
      show({
        state: "refused", failStep: "verdict", alert: refusal, alertTitle: texts.failed_title,
        alertLink: reset ? "" : resetLinkFor(answer, chip), status: "", busy: false,
      });
      return;
    }
    if (!answer.api_base) {
      await flasher.finish();
      show({
        state: "refused", failStep: "verdict", alert: texts.address_not_set,
        alertTitle: texts.failed_title, status: "", busy: false,
      });
      return;
    }
    run.ready = { mac: chip.mac, apiBase: answer.api_base };
    show({
      state: "ready", status: texts.ready, address: chip.mac, chipName: chipName(chip),
      busy: false,
    });
  }

  async function writeAndVerify(regions) {
    const wording = { writing: texts.writing, verifying: texts.verifying };
    const onStage = (stage) => show({ state: stage, status: wording[stage] });
    try {
      await flasher.writeVerified(regions, { onStage });
    } catch (error) {
      const verify = error && error.step === "verify";
      throw new StepError(verify ? "verify" : "write", verify ? error.region : "");
    }
  }

  async function prepareFrame() {
    show({ alert: "", failStep: "", busy: true });
    const target = run.ready;
    const note = ui.note ? ui.note.value.trim() : "";
    let secret = newSecretHex();
    let image = null;
    let regions = null;
    let failure = null;
    let committed = null;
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
      show({ state: "registering", status: texts.registering });
      const fields = {
        mac: target.mac,
        hardware_type: ui.type.value,
        release: ui.release.value,
        secret_sha256: secretHash,
      };
      if (note) fields.note = note;
      committed = await step("commit", () => post(config.commitUrl, fields));
    } catch (error) {
      failure = error instanceof StepError ? error : new StepError("write");
    } finally {
      secret = null;
      image = null;
      regions = null;
      dropRun();
      await flasher.finish();
    }
    if (failure) {
      fail(failure);
      return;
    }
    if (ui.note) ui.note.value = "";
    showDone(committed, note);
    show({ state: "done", failStep: "", status: texts.done, address: "", busy: false });
  }

  // ---- the frame is registered: label link, first contact -----------------

  function formatMah(value) {
    // The group separator is whatever sits between the digits of a sample number.
    const separator = texts.number_sample.replace(/\d/g, "");
    return String(value).replace(/\B(?=(\d{3})+(?!\d))/g, separator);
  }

  /** The words for a first-contact state, or null for one this page does not know. */
  function contactText(state, firmware) {
    if (state === "waiting") return contact.notYet;
    if (state === "enrolled") return texts.contact_enrolled;
    if (state === "paired") return texts.contact_paired;
    if (state === "seen") {
      return firmware ? fill(texts.contact_seen_firmware, String(firmware)) : texts.contact_seen;
    }
    return null;
  }

  function applyContact(answer) {
    const state = answer && answer.state;
    const words = contactText(state, answer && answer.fw_version);
    if (words === null) return;
    ui.contact.textContent = words;
    ui.contact.dataset.contact = state;
    ui.contactHint.hidden = state !== "waiting";
    if (contact.listState) {
      contact.listState.textContent = texts.contact_label + ": " + words;
      contact.listState.dataset.contact = state;
    }
    if (state === "seen" || state === "paired") stopPolling();
  }

  function stopPolling() {
    contact.active = false;
    contact.generation += 1;
    if (contact.timer !== null) clearTimeout(contact.timer);
    contact.timer = null;
  }

  async function pollContact(labelId, generation) {
    if (contact.inFlight) return;
    contact.inFlight = true;
    try {
      const response = await fetch(config.statusPrefix + labelId, {
        credentials: "same-origin",
        cache: "no-store",
      });
      if (response.ok) {
        const answer = await response.json();
        if (generation === contact.generation) applyContact(answer);
      }
    } catch (_error) {
      // The next tick asks again; the line keeps what it last said.
    } finally {
      contact.inFlight = false;
    }
  }

  function tickPolling(labelId, generation) {
    if (generation !== contact.generation) return;
    if (Date.now() - contact.started >= POLL_GIVE_UP_MS) {
      contact.active = false;
      contact.timer = null;
      return;
    }
    contact.timer = setTimeout(() => tickPolling(labelId, generation), POLL_INTERVAL_MS);
    pollContact(labelId, generation);
  }

  function startPolling(labelId) {
    stopPolling();
    contact.active = true;
    contact.started = Date.now();
    const generation = contact.generation;
    contact.visible = () => {
      if (contact.active && !document.hidden && generation === contact.generation) {
        pollContact(labelId, generation);
      }
    };
    contact.timer = setTimeout(() => tickPolling(labelId, generation), POLL_INTERVAL_MS);
  }

  /** Replace the page's list of prepared frames with the server's own
   * rendering of it, then keep the new frame's first-contact state beside it. */
  async function refreshRecent(labelId) {
    const current = document.querySelector(".prepare-recent");
    if (!current) return;
    try {
      const response = await fetch(window.location.pathname, {
        credentials: "same-origin",
        cache: "no-store",
      });
      if (!response.ok) return;
      const parsed = new DOMParser().parseFromString(await response.text(), "text/html");
      // Another frame was started while this was loading: its panel owns the list now.
      if (contact.labelId !== labelId) return;
      const fresh = parsed.querySelector(".prepare-recent");
      if (!fresh) return;
      const adopted = document.importNode(fresh, true);
      const link = adopted.querySelector('a[href$="/' + labelId + '"]');
      const detail = link && link.closest(".row") && link.closest(".row").querySelector(".row__detail");
      if (detail) {
        const state = document.createElement("span");
        state.className = "prepare-recent__id";
        state.dataset.contact = ui.contact.dataset.contact;
        state.textContent = texts.contact_label + ": " + ui.contact.textContent;
        detail.appendChild(state);
        contact.listState = state;
      }
      current.replaceWith(adopted);
    } catch (_error) {
      // The list is a convenience: the label link above it is what matters.
    }
  }

  function showDone(answer, note) {
    const labelId = LABEL_ID.test((answer && answer.label_id) || "") ? answer.label_id : "";
    const pack = !reset && answer && answer.pack_mah ? answer.pack_mah : null;
    ui.donePack.textContent = pack === null ? "" : fill(texts.pack_value, formatMah(pack));
    ui.doneNote.textContent = note ? fill(texts.pack_note, note) : "";
    ui.donePack.parentElement.hidden = pack === null && !note;
    if (labelId) {
      ui.labelLink.href = config.labelPrefix + labelId;
      ui.labelLink.hidden = false;
    } else {
      ui.labelLink.hidden = true;
    }
    ui.contact.textContent = contact.notYet;
    ui.contact.dataset.contact = "waiting";
    ui.contactHint.hidden = false;
    contact.listState = null;
    ui.done.hidden = false;
    contact.labelId = labelId;
    if (labelId) {
      startPolling(labelId);
      refreshRecent(labelId);
    }
  }

  function hideDone() {
    stopPolling();
    contact.listState = null;
    contact.labelId = "";
    ui.done.hidden = true;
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

  /** The type, release and expected address a link carries in its URL
   * fragment: only values this page knows are used, and the fragment is
   * removed from the address bar once it has been read. */
  function applyPrefill() {
    const fragment = window.location.hash.replace(/^#/, "");
    if (!fragment) return;
    const params = new URLSearchParams(fragment);
    const type = params.get("type") || "";
    const release = params.get("release") || "";
    const address = params.get("address") || "";
    if (Array.from(ui.type.options).some((option) => option.value === type)) {
      ui.type.value = type;
      showType();
      const known = Array.from(ui.release.options).some(
        (option) => option.dataset.type === type && option.value === release);
      if (known) ui.release.value = release;
    }
    if (ADDRESS.test(address)) {
      prefill.address = normalizeAddress(address);
      ui.expected.textContent = prefill.address.match(/../g).join(":");
    }
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
  }

  ui.type.addEventListener("change", () => {
    showType();
    loadRelease();
  });
  ui.release.addEventListener("change", loadRelease);
  ui.next.addEventListener("click", () => show({ started: true, status: texts.ready_to_connect }));
  ui.connect.addEventListener("click", guarded(chooseFrame));
  ui.retry.addEventListener("click", guarded(chooseFrame));
  ui.startOver.addEventListener("click", startOver);
  ui.another.addEventListener("click", beginRun);
  if (ui.confirm) ui.confirm.addEventListener("input", render);
  ui.go.addEventListener("click", prepareFrame);
  document.addEventListener("visibilitychange", () => {
    if (contact.visible) contact.visible();
  });
  window.addEventListener("pagehide", () => {
    dropRun();
    stopPolling();
    flasher.finish();
  });
  showType();
  if (reset) applyPrefill();
  // Web Serial is detected, not inferred from a browser name.
  if (!("serial" in navigator)) {
    show({
      state: "unsupported", alert: texts.unsupported_browser,
      alertTitle: texts.unsupported_title, status: "",
    });
    return;
  }
  loadRelease();
}

start();
