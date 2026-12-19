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
 * port and drops the secret. Once the frame is registered the page listens to
 * it in a fourth step, the self-test (selftest-step.js, over the host built in
 * start()), then, on a page that carries it, in a fifth, the calibration of the
 * frame's screen window (calibration-step.js): the finished panel, with the frame's
 * label link and the polling of its first-contact status, appears when the last of
 * them ends, is skipped or is confirmed. A flow that failed before the registration
 * never reaches either step.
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
import {
  createProgress, describeEvent, rowOf, rowStates, stageKey, stageRows,
} from "/static/frame-prep/progress.js";
import {
  buildSecretImage, newClaimToken, newSecretHex, sha256Hex,
} from "/static/frame-prep/nvs-image.js";
import { createCalibrationStep } from "/static/frame-prep/calibration-step.js";
import { createSelfTestStep } from "/static/frame-prep/selftest-step.js";

const MAX_LOG_LINES = 200;
const MAX_CHIP_NAME = 80;
const CANCELLED_PORT = "NotFoundError";
const STEP_ORDER = ["type", "port", "check"];
// Where a failure is shown: a step not listed here is the last one.
const STEP_OF_FAILURE = { download: "type", signature: "type", connect: "port", check: "port" };
const POLL_INTERVAL_MS = 5000;
const POLL_GIVE_UP_MS = 600000;
const LABEL_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
/** A frame id as the Fleet page takes it: a device or pending id, nothing to escape. */
const FRAME_ID = /^[A-Za-z0-9_]{1,64}$/;
const WAIT_SECONDS = /^[0-9]{1,6}$/;
const ADDRESS = /^[0-9a-f]{2}([:-]?[0-9a-f]{2}){5}$/i;
const RESETTABLE = new Set(["pending", "registered"]);
// The self-test outcomes that carry a result for every check, and the words the audit
// line accepts for each of the three checks.
const AUDITED_OUTCOMES = new Set(["passed", "confirmed", "failed"]);
const AUDITED_CHECKS = ["wifi", "battery", "display"];
const AUDITED_WORDS = new Set(["ok", "failed", "confirmed"]);
// The page states in which the bar is drawn: from the first byte written to the registration.
const PROGRESS_STATES = new Set(["writing", "verifying", "registering"]);
// The regions of a write plan the page has a name for; any other gets a generic word.
const KNOWN_REGIONS = new Set(["bootloader", "partition_table", "ota_data", "app", "nvs", "secret"]);
const STAGE_TEXT = new Map([
  ["erase", "stage_erase"], ["write", "stage_write"], ["verify", "stage_verify"],
  ["register", "stage_register"], ["restart", "stage_restart"],
]);
const SUB_TEXT = new Map([
  ["erase", "sub_write"], ["write", "sub_write"], ["verify", "sub_verify"],
  ["register", "sub_register"], ["restart", "sub_restart"],
]);
const ROW_TEXT = new Map([
  ["connect", "row_connect"], ["verify", "row_verify"], ["register", "row_register"],
  ["restart", "row_restart"],
]);
const DOT_OF_STATE = { done: "dot--ok", current: "dot--run", later: "dot--off", failed: "dot--error" };
const SVG_NS = "http://www.w3.org/2000/svg";
const ERROR_ICON = "#icon-toast-error";
const ICON_SIZE = 16;
const BYTES_PER_KB = 1024;
// Run the self-test again: the whole rewrite (finding a port, connecting, writing, restarting)
// must end within this time, and so must each attempt to connect to one candidate port. All
// the buttons of the step wait while it runs, so a hung port must never hold them for good.
const REWRITE_LIMIT_MS = 120000;
const CONNECT_LIMIT_MS = 15000;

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
    this.detail = (cause && cause.detail) || "";
    this.reason = (cause && cause.reason) || "";
  }
}

class HttpError extends Error {
  constructor(status, retryAfter, reason) {
    super("request failed");
    this.status = status;
    this.wait = WAIT_SECONDS.test(retryAfter || "") ? String(parseInt(retryAfter, 10)) : "";
    // The refusal's own word ("profile"), when the answer named one.
    this.reason = typeof reason === "string" ? reason : "";
  }
}

/** What `promise` gives, or `fallback` when `ms` pass first. */
function within(promise, ms, fallback) {
  let timer = null;
  const limit = new Promise((resolve) => {
    timer = setTimeout(() => resolve(fallback), ms);
  });
  return Promise.race([promise, limit]).finally(() => clearTimeout(timer));
}

/** The granted port that replaced `kept` (same vendor and product ids), when
 * exactly one other port could be it; with none or several the page does not
 * guess and the administrator is asked. */
async function grantedLike(kept) {
  if (!kept) return null;
  const { usbVendorId, usbProductId } = kept.getInfo();
  if (usbVendorId === undefined || usbProductId === undefined) return null;
  const granted = await navigator.serial.getPorts();
  const same = granted.filter((port) => {
    if (port === kept) return false;
    const info = port.getInfo();
    return info.usbVendorId === usbVendorId && info.usbProductId === usbProductId;
  });
  return same.length === 1 ? same[0] : null;
}

/** The port the administrator picks, or null when the chooser is cancelled or
 * cannot be shown (it needs a click, so only a click can reach it). */
async function chosenPort() {
  try {
    return await navigator.serial.requestPort();
  } catch (_error) {
    return null;
  }
}

/** `text` with its %s replaced by `value`, taken literally. */
function fill(text, value) {
  return text.replace("%s", () => value);
}

/** A whole number with the group separator of the page's language: the
 * separator is whatever sits between the digits of the sample number. */
function groupDigits(texts, value) {
  const separator = texts.number_sample.replace(/\d/g, "");
  return String(value).replace(/\B(?=(\d{3})+(?!\d))/g, separator);
}

/** The error icon, drawn from the symbol the page already carries; it is
 * beside words and so hidden from assistive technology. */
function errorIcon(className) {
  const icon = document.createElementNS(SVG_NS, "svg");
  icon.setAttribute("class", "icon " + className);
  icon.setAttribute("width", String(ICON_SIZE));
  icon.setAttribute("height", String(ICON_SIZE));
  icon.setAttribute("aria-hidden", "true");
  icon.setAttribute("focusable", "false");
  const use = document.createElementNS(SVG_NS, "use");
  use.setAttribute("href", ERROR_ICON);
  icon.append(use);
  return icon;
}

/**
 * What step 3 draws while a frame is written: the bar, the share written, the
 * stage in progress with its sentence and the list of stages. Every text is set
 * with textContent from the page's own wording, and a region's name is looked
 * up in a fixed table, so nothing an event carries is ever placed as markup.
 * Each write is written only when it changes, and `stage(described)` says
 * whether the stage did, so the caller speaks it to the status line once.
 * When the write fails, `fail(step, region)` keeps the block as it was and marks
 * the stage that failed with an icon and a word; `clear()` removes all of it.
 */
function createProgressView(ui, texts) {
  const lang = document.documentElement.lang || undefined;
  const percentFormat = new Intl.NumberFormat(lang, { style: "percent", maximumFractionDigits: 0 });
  let model = null;
  let current = null;
  let lastKey = "";
  let items = new Map();
  let failure = null;
  const labelledBy = ui.bar.getAttribute("aria-labelledby");
  const lineIcon = { element: null };

  const put = (element, text) => {
    if (element.textContent !== text) element.textContent = text;
  };
  const percent = (fraction) => percentFormat.format(Math.floor(fraction * 100) / 100);
  const regionText = (name) => (KNOWN_REGIONS.has(name) ? texts["region_" + name] : texts.region_other);
  const capital = (text) => text.charAt(0).toLocaleUpperCase(lang) + text.slice(1);
  const rowLabel = (id) => (ROW_TEXT.has(id) ? texts[ROW_TEXT.get(id)] : capital(regionText(id)));

  function stageText(described) {
    const key = STAGE_TEXT.get(described.stage);
    if (!key) return "";
    return fill(described.again ? texts.stage_write_again : texts[key], regionText(described.region));
  }

  function subText(described) {
    if (described.again) return fill(texts.sub_retry, String(described.attempt));
    const key = SUB_TEXT.get(described.stage);
    return key ? texts[key] : "";
  }

  function wordFor(id, state) {
    if (state === "done") return texts.d_done;
    if (state === "later") return texts.d_waiting;
    if (state === "failed") return texts.d_failed;
    if (current.stage === "erase") return texts.d_erasing;
    if (current.stage === "write") {
      return current.again ? texts.d_again : texts.d_writing + " " + percent(model.regionFraction(id));
    }
    return texts.d_progress;
  }

  function makeItem(id, size) {
    const item = document.createElement("li");
    item.className = "prepare-stages__item";
    item.dataset.stage = id;
    const name = document.createElement("span");
    name.className = "prepare-stages__name";
    name.textContent = rowLabel(id);
    const meta = document.createElement("span");
    meta.className = "prepare-stages__meta";
    if (size !== null) {
      const kilobytes = document.createElement("span");
      kilobytes.className = "prepare-stages__size";
      kilobytes.textContent = fill(texts.size_kb, groupDigits(texts, Math.max(1, Math.ceil(size / BYTES_PER_KB))));
      meta.append(kilobytes);
    }
    const state = document.createElement("span");
    state.className = "prepare-stages__state";
    const dot = document.createElement("i");
    const word = document.createElement("span");
    state.append(dot, word);
    meta.append(state);
    item.append(name, meta);
    return { item, state, dot, word, icon: null };
  }

  /** The icon of a failed row stands where its dot does; no other row has one. */
  function markRow(entry, failed) {
    if (failed && entry.icon === null) {
      entry.icon = errorIcon("prepare-stages__icon");
      entry.state.insertBefore(entry.icon, entry.dot);
    } else if (!failed && entry.icon !== null) {
      entry.icon.remove();
      entry.icon = null;
    }
  }

  function paintRows() {
    const ids = [...items.keys()];
    const states = rowStates(ids, rowOf(current), (id) => model.regionFraction(id) >= 1);
    ids.forEach((id, index) => {
      const entry = items.get(id);
      // The connection is over before anything is written.
      let state = id === "connect" ? "done" : states[index];
      if (state === "current" && failure !== null) state = "failed";
      entry.item.dataset.stageState = state;
      if (state === "current") entry.item.setAttribute("aria-current", "step");
      else entry.item.removeAttribute("aria-current");
      entry.dot.className = "dot " + DOT_OF_STATE[state];
      markRow(entry, state === "failed");
      put(entry.word, wordFor(id, state));
    });
  }

  /** The stage a failure of `step` is shown at: the one in progress for a
   * write, the verification of the region that differed, the registration. */
  function failedStage(step, region) {
    if (step === "verify") {
      return { stage: "verify", region: region || (current ? current.region : ""), again: false, attempt: 0 };
    }
    if (step === "commit") return { stage: "register", region: "", again: false, attempt: 0 };
    if (current !== null && (current.stage === "erase" || current.stage === "write")) return current;
    return { stage: "write", region: region || "", again: false, attempt: 0 };
  }

  /** Back to the look of a write in progress: no failed mark, icon or name on the bar. */
  function unmarkFailure() {
    failure = null;
    delete ui.progressBlock.dataset.failed;
    if (lineIcon.element !== null) lineIcon.element.remove();
    lineIcon.element = null;
    ui.bar.removeAttribute("aria-label");
    if (labelledBy !== null) ui.bar.setAttribute("aria-labelledby", labelledBy);
  }

  function scale(fraction) {
    const top = Number(ui.bar.max);
    return fraction >= 1 ? top : Math.min(top - 1, Math.floor(fraction * top));
  }

  return {
    /** A new write: the bar empty, the list one row per stage, nothing yet in progress. */
    begin(regions, progress) {
      unmarkFailure();
      model = progress;
      current = null;
      lastKey = "";
      ui.bar.value = 0;
      put(ui.stage, "");
      put(ui.sub, "");
      put(ui.percent, percent(0));
      const sizes = new Map(regions.map((region) => [region.name, region.data.length]));
      items = new Map(stageRows(regions).map((id) => [id, makeItem(id, sizes.has(id) ? sizes.get(id) : null)]));
      ui.stages.replaceChildren(...[...items.values()].map((entry) => entry.item));
    },
    /** The stage in progress; its wording, or null when it is the one already shown. */
    stage(described) {
      const key = stageKey(described);
      if (model === null || key === lastKey) return null;
      lastKey = key;
      current = described;
      const text = stageText(described);
      put(ui.stage, text);
      put(ui.sub, subText(described));
      paintRows();
      return text;
    },
    /** The share written, 0..1, on the bar, in words and in the row being written. */
    paint(fraction) {
      ui.bar.value = scale(fraction);
      put(ui.percent, percent(fraction));
      if (current !== null && current.stage === "write") paintRows();
    },
    /** The write is over: nothing of it is kept. */
    end() {
      model = null;
      current = null;
      lastKey = "";
      items = new Map();
      ui.stages.replaceChildren();
    },
    /** True while the block shows a write that failed. */
    failed() {
      return failure !== null;
    },
    /** The write failed at `step` ("write", "verify" or "commit"): the bar stays
     * where it was, the failed stage and region are marked, everything before
     * it stays done. False when no write was begun, so there is nothing to mark. */
    fail(step, region) {
      if (model === null) return false;
      failure = failedStage(step, region);
      current = failure;
      lastKey = stageKey(failure);
      const marker = model.fail(failure.stage, failure.region);
      const text = stageText(failure);
      put(ui.stage, text);
      put(ui.sub, texts.sub_failed_bar);
      put(ui.percent, texts.d_failed + " \u00b7 " + percent(marker.fraction));
      ui.progressBlock.dataset.failed = "";
      if (lineIcon.element === null) {
        lineIcon.element = errorIcon("prepare-progress__icon");
        ui.stage.parentNode.insertBefore(lineIcon.element, ui.stage);
      }
      ui.bar.removeAttribute("aria-labelledby");
      ui.bar.setAttribute("aria-label", text + " \u00b7 " + texts.d_failed);
      paintRows();
      return true;
    },
    /** A new run starts: the bar empty and hidden by the page, nothing of the last run kept. */
    clear() {
      unmarkFailure();
      this.end();
      ui.bar.value = 0;
      put(ui.stage, "");
      put(ui.sub, "");
      put(ui.percent, "");
    },
  };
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
    // Only on the Prepare page: a reset keeps the frame's profile.
    profile: byId("prepare-profile"),
    recommended: byId("prepare-recommended"),
    summary: byId("prepare-summary-type"),
    summaryCheck: byId("prepare-summary-check"),
    typeName: byId("prepare-type-name"),
    chip: byId("prepare-chip"),
    facts: byId("prepare-facts"),
    next: byId("prepare-continue"),
    connect: byId("prepare-connect"),
    go: byId("prepare-go"),
    retry: byId("prepare-retry"),
    another: byId("prepare-another"),
    backType: byId("prepare-back-type"),
    backPort: byId("prepare-back-port"),
    details: byId("prepare-details"),
    addressRow: byId("prepare-address-row"),
    address: byId("prepare-address"),
    expectedRow: byId("prepare-expected-row"),
    expected: byId("prepare-expected"),
    confirm: byId("prepare-confirm"),
    confirmHelp: byId("prepare-confirm-help"),
    confirmMatch: byId("prepare-confirm-match"),
    alert: byId("prepare-alert"),
    progressBlock: byId("prepare-progress-block"),
    bar: byId("prepare-progress"),
    stage: byId("prepare-stage"),
    percent: byId("prepare-percent"),
    sub: byId("prepare-sub"),
    stages: byId("prepare-stages"),
    status: byId("prepare-status"),
    log: byId("prepare-log"),
    done: byId("prepare-done"),
    donePack: byId("prepare-done-pack"),
    donePackRow: byId("prepare-done-pack-row"),
    labelLink: byId("prepare-label-link"),
    openInFleet: byId("prepare-open-in-fleet"),
    contact: byId("prepare-contact"),
    contactDot: byId("prepare-contact-dot"),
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
 * shown). A finished frame collapses all three above the finished panel. */
function stepStates(model) {
  if (model.state === "done") return { type: "done", port: "done", check: "done" };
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
  const view = createProgressView(ui, texts);
  // What step 4 holds for the frame just registered: the commit's answer for
  // the finished panel, the release's manifest for a re-run, the held outcome.
  const selfTestHold = { commit: null, manifest: null, result: null };
  const selfTest = createSelfTestStep({
    texts,
    host: {
      now: () => Date.now(),
      setTimer: (callback, ms) => setTimeout(callback, ms),
      clearTimer: (handle) => clearTimeout(handle),
      listen: (options) => flasher.listen(options),
      rewriteNvs: (address, accept) => rewriteNvs(accept),
      result: (report) => settleSelfTest(report),
    },
  });
  // What the calibration step holds for the frame just registered: the commit's answer,
  // for the finished panel that follows the step.
  const calibrationHold = { answer: null };
  const calibration = document.querySelector('[data-prepare-step="calibration"]')
    ? createCalibrationStep({
      texts,
      urls: config,
      host: {
        now: () => Date.now(),
        setTimer: (callback, ms) => setTimeout(callback, ms),
        clearTimer: (handle) => clearTimeout(handle),
        get: (url) => answerOf(() => fetch(url, { credentials: "same-origin", cache: "no-store" })),
        post: (url, fields, options) => answerOf(() => postRaw(url, fields, options)),
        result: (report) => settleCalibration(report),
      },
    })
    : null;
  const alertHome = { parent: ui.alert.parentNode, next: ui.alert.nextSibling };
  const contact = {
    generation: 0, timer: null, started: 0, active: false, inFlight: false,
    notYet: ui.contact.textContent,
  };

  function placeAlert(step) {
    if (model.state === "unsupported") {
      // A browser that cannot run the flow is told above every step.
      const steps = ui.mount.querySelector(".pair-steps");
      if (steps && ui.alert.nextSibling !== steps) steps.parentNode.insertBefore(ui.alert, steps);
    } else if (step === "check") {
      if (ui.alert.parentNode !== alertHome.parent) {
        alertHome.parent.insertBefore(ui.alert, alertHome.next);
      }
    } else if (ui.alert.parentNode !== ui.bodies[step]) {
      ui.bodies[step].appendChild(ui.alert);
    }
  }

  /** The release's version as people read it: the tag without its prefix. */
  function versionText() {
    return ui.release.value.replace(/^fw-v/, "");
  }

  /** The line a finished first step collapses to: the type, the profile's
   * plain name (Prepare only) and the release. */
  function summaryText() {
    const chosen = ui.type.selectedOptions[0];
    const name = chosen ? chosen.dataset.short || chosen.dataset.name : "";
    if (!ui.profile) return fill(fill(texts.summary_type, name), versionText());
    const profile = ui.profile.value ? ui.profile.selectedOptions[0].dataset.short : "";
    return fill(fill(fill(texts.summary_type_profile, name), profile), versionText());
  }

  /** Whether step 1 still waits for its profile: never on the reset page. */
  function profileMissing() {
    return Boolean(ui.profile) && !ui.profile.value;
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
    ui.progressBlock.hidden = !(PROGRESS_STATES.has(model.state) || view.failed());
    // Assigning the same text again would make a live region read it again.
    if (ui.status.textContent !== model.status) ui.status.textContent = model.status;
    // The finished panel and the progress block say what the status line says:
    // keep it for assistive technology only.
    // Once the typed address matches, the reset's "check, type, reset" line has
    // nothing left to ask: the match line and the button say it.
    ui.status.classList.toggle(
      "visually-hidden", model.state === "done" || PROGRESS_STATES.has(model.state)
        || (reset && model.state === "ready" && confirmed()));
    ui.summary.textContent = summaryText();
    ui.summaryCheck.textContent = fill(texts.summary_check, versionText());
    ui.recommended.hidden = !(ui.release.selectedOptions[0]
      && ui.release.selectedOptions[0].hasAttribute("data-recommended"));
    ui.address.textContent = model.address;
    ui.chip.textContent = model.chipName;
    ui.addressRow.hidden = !model.address;
    ui.facts.hidden = !model.address;
    const locked = unsupported || model.busy;
    ui.type.disabled = locked;
    ui.release.disabled = locked;
    if (ui.profile) ui.profile.disabled = locked;
    ui.next.disabled = locked || !session.files || profileMissing();
    ui.connect.disabled = locked || !session.files;
    ui.go.disabled = locked || !run.ready || (reset && !confirmed());
    if (ui.confirm) ui.confirm.disabled = locked || !run.ready;
    if (ui.confirmMatch) {
      ui.confirmMatch.hidden = !confirmed();
      ui.confirmHelp.hidden = confirmed();
    }
    if (ui.expectedRow) ui.expectedRow.hidden = !prefill.address;
    const failed = failedAtCheck(model);
    ui.go.hidden = model.state === "done" || failed;
    ui.retry.disabled = locked;
    ui.retry.hidden = !failed;
    ui.details.hidden = !failed;
    ui.another.disabled = locked;
    ui.backType.disabled = locked;
    ui.backPort.disabled = locked;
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

  /** The request of a POST with the anti-forgery token; it starts at once, so a
   * keepalive request is on its way before the page can go. */
  function postRaw(url, fields, options) {
    const body = new URLSearchParams(fields);
    body.set("csrf_token", ui.csrf ? ui.csrf.value : "");
    return fetch(url, {
      method: "POST",
      body,
      credentials: "same-origin",
      cache: "no-store",
      ...options,
    });
  }

  /** What a request answered as { status, body }, whatever the status: body is the
   * parsed JSON answer or null. Rejects only when the network fails. */
  async function answerOf(send) {
    const response = await send();
    let body = null;
    try {
      body = await response.json();
    } catch (_error) {
      body = null;
    }
    return { status: response.status, body };
  }

  async function post(url, fields, options) {
    const response = await postRaw(url, fields, options);
    if (!response.ok) throw new HttpError(response.status, response.headers.get("Retry-After"));
    return response.json();
  }

  /** Like post, and a refusal carries the word its answer names (`error`). */
  async function postNamed(url, fields) {
    const response = await postRaw(url, fields);
    if (response.ok) return response.json();
    let reason = "";
    try {
      const body = await response.json();
      reason = body && typeof body.error === "string" ? body.error : "";
    } catch (_error) {
      reason = "";
    }
    throw new HttpError(response.status, response.headers.get("Retry-After"), reason);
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
    dropSelfTest();
    view.clear();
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
    if (error.step === "commit" && error.reason === "profile") return texts.profile_refused;
    if (error.step === "check" && error.status === 503) return texts.failed_check_unavailable;
    if (error.step === "check" && error.status === 429) {
      return error.wait ? fill(texts.failed_throttled, error.wait) : texts.failed_throttled_soon;
    }
    if (error.step === "write" && error.region) return fill(texts.failed_write_region, error.region);
    return fill(texts["failed_" + error.step] || texts.failed_write, error.region || texts.region_other);
  }

  function fail(error) {
    dropRun();
    // The library's own words, when it gave any, go to the details for support.
    if (error.detail) log(error.step + ": " + error.detail);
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

  function clearLog() {
    lines.length = 0;
    ui.log.textContent = "";
  }

  /** Connect to the chip on `port`; null when it cannot be reached in time. The
   * chip's own words never go to the details for support: nothing is shown of it. */
  async function connectWithin(port) {
    const chip = await within(flasher.connect(port).catch(() => null), CONNECT_LIMIT_MS, null);
    if (chip === null) await flasher.finish();
    return chip;
  }

  /** The port of the last session, then a granted port with the same ids,
   * then the chooser: each tried only when the one before gave no chip. */
  async function reachFrame(over) {
    const kept = flasher.lastPort();
    const candidates = [() => kept, () => grantedLike(kept), chosenPort];
    for (const candidate of candidates) {
      const port = await Promise.resolve().then(candidate).catch(() => null);
      if (over.done) return null;
      const chip = port ? await connectWithin(port) : null;
      if (chip !== null) return over.done ? null : chip;
    }
    return null;
  }

  /** The re-run proper. The chip's address is checked with `accept` before the
   * first byte is written, and only the settings area is written. */
  async function rewriteWork(accept, over) {
    const chip = await reachFrame(over);
    if (chip === null) return "no_port";
    if (!accept(chip.mac)) {
      await flasher.finish();
      return "wrong_frame";
    }
    const built = selfTestHold.manifest ? plan.nvsClearRegion(selfTestHold.manifest) : { ok: false };
    if (!built.ok || over.done) {
      await flasher.finish();
      return "write_failed";
    }
    try {
      await flasher.writeVerified([built.region], {});
    } catch (_error) {
      await flasher.finish();
      return "write_failed";
    }
    await flasher.finish();
    return "done";
  }

  /** Run the self-test again: clear the frame's settings area and restart it so
   * its first start repeats. One of "done", "wrong_frame", "no_port" or
   * "write_failed"; never throws, and never takes longer than REWRITE_LIMIT_MS. */
  async function rewriteNvs(accept) {
    const over = { done: false };
    const answer = await within(rewriteWork(accept, over).catch(() => "write_failed"),
      REWRITE_LIMIT_MS, "write_failed");
    if (answer !== "done") {
      over.done = true;
      await flasher.finish();
    }
    return answer;
  }

  /** The steps after the write over for good: their readers stopped, the port
   * released, nothing of the frame they were listening to kept. The calibration
   * screen is ended on the server first, so a frame is never left showing rulers. */
  function dropSelfTest() {
    if (calibration) {
      calibration.finish({ keepalive: true }).catch(() => {});
      calibration.destroy();
    }
    selfTest.destroy();
    flasher.forgetPort();
    selfTestHold.commit = null;
    selfTestHold.manifest = null;
    selfTestHold.result = null;
    calibrationHold.answer = null;
    delete ui.mount.dataset.selftestResult;
    delete ui.mount.dataset.calibrationResult;
  }

  /** Step 4 ended (Done, Continue anyway or Skip): the outcome is held, in
   * words only, and the calibration step follows, or the finished panel of the
   * registered frame when the page has no such step or the frame has no label. */
  function settleSelfTest(report) {
    selfTestHold.result = report;
    ui.mount.dataset.selftestResult = JSON.stringify(report);
    selfTestHold.manifest = null;
    const answer = selfTestHold.commit;
    selfTestHold.commit = null;
    recordSelfTest(report, answer);
    if (calibration && answer && LABEL_ID.test(answer.label_id || "")) {
      calibrationHold.answer = answer;
      calibration.begin(answer.label_id);
      return;
    }
    finishPreparation(answer);
  }

  /** The calibration step ended (saved, skipped or not needed): the finished panel. */
  function settleCalibration(report) {
    ui.mount.dataset.calibrationResult = JSON.stringify(report);
    const answer = calibrationHold.answer;
    calibrationHold.answer = null;
    finishPreparation(answer);
  }

  function finishPreparation(answer) {
    showDone(answer);
    show({ status: texts.done });
  }

  /** One audit line for the self-test, when step 4 is left after a result: the
   * label of the frame just registered and one word per check, as the step
   * reported them, and nothing else. A run with no result (skipped before one,
   * a release that does not report, a lost board) posts nothing. A refused or
   * failed post is not shown and does not stop the flow. */
  function recordSelfTest(report, answer) {
    if (!config.selftestUrl || !answer || typeof answer.label_id !== "string") return;
    if (!AUDITED_OUTCOMES.has(report.outcome)) return;
    const fields = { label_id: answer.label_id };
    for (const check of AUDITED_CHECKS) {
      const word = report.checks && report.checks[check];
      if (!AUDITED_WORDS.has(word)) return;
      fields[check] = word;
    }
    try {
      post(config.selftestUrl, fields, { keepalive: true }).catch(() => {});
    } catch (error) {
      // The line is a convenience; the flow does not depend on it.
    }
  }

  /** Back to step 2 for the next frame: a new run, the terminal, the
   * address, the alert and the finished panel cleared (and the address a reset
   * was opened for, which belonged to the frame just done). Only the hardware type
   * and the release (and the files loaded for them) stay. */
  function beginRun() {
    dropRun();
    dropSelfTest();
    view.clear();
    // The address the page was opened for belonged to the frame just done.
    prefill.address = "";
    hideDone();
    clearLog();
    show({
      state: "idle", failStep: "", alert: "", address: "", chipName: "", busy: false,
      status: texts.ready_to_connect,
    });
  }

  /** Back from step 2 to step 1: the chip, the alert and the terminal are
   * dropped, and the type and the release can be changed. */
  function backToType() {
    dropRun();
    dropSelfTest();
    view.clear();
    prefill.address = "";
    clearLog();
    show({
      state: "idle", started: false, failStep: "", alert: "", address: "", chipName: "",
      busy: false, status: "",
    });
  }

  /** Prepare the next frame: a new run, and on the Prepare page step 1 opens
   * again with no profile chosen, so every frame gets one someone picked. */
  function nextFrame() {
    beginRun();
    if (!ui.profile) return;
    ui.profile.value = "";
    show({ started: false, status: "" });
  }

  /** Back from step 3 to step 2: the port is released, then a new run. */
  async function backToPort() {
    dropRun();
    show({ busy: true });
    await flasher.finish();
    beginRun();
  }

  /** Try again (and Connect): a new run, so the last chip, the typed address and
   * the terminal of a failed attempt are gone; the secret never outlives its
   * attempt, so the next write makes a new one. */
  async function chooseFrame() {
    dropRun();
    dropSelfTest();
    view.clear();
    clearLog();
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
    run.ready = { mac: chip.mac, apiBase: answer.api_base, companion: answer.companion_origin };
    show({
      state: "ready", status: texts.ready || "", address: chip.mac, chipName: chipName(chip),
      busy: false,
    });
  }

  /** Name the stage in progress: the status line, a live region, is written
   * once per stage, never once per block. */
  function enterStage(described, patch = {}) {
    const text = view.stage(described);
    show(text === null ? patch : { ...patch, status: text });
  }

  async function writeAndVerify(regions) {
    const progress = createProgress(regions);
    view.begin(regions, progress);
    const onStage = (stage) => {
      show({ state: stage });
      if (stage === "verifying") view.paint(progress.complete());
    };
    const onEvent = (event) => {
      enterStage(describeEvent(event));
      if (event.stage === "write") {
        view.paint(progress.onWrite(event.region, event.written, event.total));
      }
    };
    try {
      await flasher.writeVerified(regions, { onStage, onEvent });
    } catch (error) {
      const verify = error && error.step === "verify";
      throw new StepError(verify ? "verify" : "write", error.region, error);
    }
  }

  async function prepareFrame() {
    show({ alert: "", failStep: "", busy: true });
    const target = run.ready;
    let secret = newSecretHex();
    let claim = newClaimToken();
    let image = null;
    let regions = null;
    let failure = null;
    let committed = null;
    try {
      const inputs = { secret, apiBase: target.apiBase, claim, selfTest: true };
      // The frame's setup pages send the person on to the companion; a server
      // without its address configured prepares a frame without it.
      if (typeof target.companion === "string" && target.companion) {
        inputs.companion = target.companion;
      }
      image = buildSecretImage(inputs, session.manifest.regions.secret.size);
      const secretHash = await sha256Hex(secret);
      const claimHash = await sha256Hex(claim);
      const built = plan.buildWritePlan(session.manifest, session.files, image);
      if (!built.ok) throw new StepError("plan");
      regions = built.regions;
      await writeAndVerify(regions);
      enterStage(describeEvent({ stage: "register" }), { state: "registering" });
      const fields = {
        mac: target.mac,
        hardware_type: ui.type.value,
        release: ui.release.value,
        secret_sha256: secretHash,
        claim_sha256: claimHash,
      };
      if (ui.profile) fields.profile = ui.profile.value;
      committed = await step("commit", () => postNamed(config.commitUrl, fields));
      enterStage(describeEvent({ stage: "restart" }));
    } catch (error) {
      failure = error instanceof StepError ? error : new StepError("write");
    } finally {
      secret = null;
      claim = null;
      image = null;
      regions = null;
      dropRun();
      await flasher.finish();
      if (!failure) view.end();
    }
    if (failure) {
      view.fail(failure.step, failure.region);
      fail(failure);
      return;
    }
    selfTestHold.commit = committed;
    selfTestHold.manifest = session.manifest;
    show({ state: "done", failStep: "", status: "", address: "", busy: false });
    selfTest.begin(target.mac);
  }

  // ---- the frame is registered: label link, first contact -----------------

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

  /** Green once the frame has been seen or paired, amber before. */
  function paintContactDot(state) {
    const reached = state === "seen" || state === "paired";
    ui.contactDot.classList.toggle("dot--ok", reached);
    ui.contactDot.classList.toggle("dot--warn", !reached);
  }

  function applyContact(answer) {
    const state = answer && answer.state;
    const words = contactText(state, answer && answer.fw_version);
    if (words === null) return;
    ui.contact.textContent = words;
    ui.contact.dataset.contact = state;
    paintContactDot(state);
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

  function showDone(answer) {
    const labelId = LABEL_ID.test((answer && answer.label_id) || "") ? answer.label_id : "";
    const pack = !reset && answer && answer.pack_mah ? answer.pack_mah : null;
    ui.donePack.textContent = pack === null ? "" : fill(texts.pack_value, groupDigits(texts, pack));
    ui.donePackRow.hidden = pack === null;
    if (labelId) {
      ui.labelLink.href = config.labelPrefix + labelId;
      ui.labelLink.hidden = false;
    } else {
      ui.labelLink.hidden = true;
    }
    const frameId = answer && FRAME_ID.test(answer.frame_id || "") ? answer.frame_id : "";
    ui.openInFleet.href = frameId ? "/fleet?frame=" + frameId : "/fleet";
    ui.contact.textContent = contact.notYet;
    ui.contact.dataset.contact = "waiting";
    paintContactDot("waiting");
    ui.done.hidden = false;
    if (labelId) startPolling(labelId);
  }

  function hideDone() {
    stopPolling();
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
  ui.another.addEventListener("click", nextFrame);
  if (ui.profile) ui.profile.addEventListener("change", render);
  ui.backType.addEventListener("click", backToType);
  ui.backPort.addEventListener("click", guarded(backToPort));
  if (ui.confirm) ui.confirm.addEventListener("input", render);
  ui.go.addEventListener("click", prepareFrame);
  document.addEventListener("visibilitychange", () => {
    if (contact.visible) contact.visible();
  });
  window.addEventListener("pagehide", () => {
    dropRun();
    dropSelfTest();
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
