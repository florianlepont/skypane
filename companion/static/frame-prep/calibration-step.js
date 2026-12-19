/*
 * SkyPane companion - frame-prep/calibration-step.js.
 *
 * The behaviour of the calibration step of Prepare a frame (and of Reset a
 * frame): it asks for the calibration screen of the frame that was just
 * prepared, says where that stands, takes the four hidden-pixel counts the
 * administrator reads on the rulers and reports how the step ended. It is a
 * module of its own over an injected host, so it can be proven before a page
 * uses it.
 *
 * The frame is known by its label id only. The routes answer by that id, so
 * neither the frame's address nor its secret is ever here, in a request or in
 * the markup.
 *
 * What it asks. As soon as it begins it reads the frame's state; for a frame
 * type that draws on the whole screen it settles to "not needed" and asks for
 * nothing more. Otherwise it asks for the calibration screen at once, so the
 * frame's first wake shows the rulers rather than the pairing screen, and polls
 * the state (and, until the frame has made its first contact, the contact
 * state) to say whether the frame is still to connect, will show the screen at
 * its next wake, shows it, or has ended it. Save posts the four counts once and
 * ends the step; Skip ends the screen without storing anything; Run again asks
 * for the screen once more after it ended. Every refusal is shown in plain
 * words and Skip always remains possible.
 *
 * The photo. On a frame that takes a window the step also attaches the photo reader
 * (calibration-photo-form.js) to the photo block in the step and to its four fields, so
 * a photo of the rulers can propose the four counts; the reader is detached when the
 * step ends or is torn down. The photo is read in the browser and goes nowhere: this
 * module never sees it, and Save posts the four numbers only.
 *
 * What it writes. Only fixed words from the page's configuration and the
 * four numbers the server answered, always through textContent, hidden,
 * disabled and attribute writes. What changed since the last render is the only
 * thing written, so the status line stays quiet for a screen reader.
 *
 * The host (all members required):
 *   now()                       the clock, in milliseconds
 *   setTimer(callback, ms)      a timer handle; clearTimer(handle) cancels it
 *   get(url)                    a promise of { status, body } for a GET, body
 *                               being the parsed JSON answer or null
 *   post(url, fields, options)  the same for a POST of the fields (the host
 *                               adds the page's anti-forgery token); options
 *                               may hold keepalive. Both reject only when
 *                               the network fails; a refusal is an answer.
 *   result(report)              the one outward channel, called once when the
 *                               step ends: { outcome } with outcome one of
 *                               saved (and margins: [left, top, right,
 *                               bottom]), skipped or not_needed.
 *
 * `urls` holds calibrationPrefix (the state route, followed by the label id),
 * calibrationUrl (the route that starts, finishes and saves) and statusPrefix
 * (the first-contact route, followed by the label id).
 */

const STEP_SELECTOR = '[data-prepare-step="calibration"]';
const PHOTO_BLOCK = "[data-calibration-photo]";
const PHOTO_MODULE = "/static/frame-prep/calibration-photo-form.js";
const ID_PREFIX = "prepare-calibration-";
const SIDES = ["left", "top", "right", "bottom"];
const REFUSAL_KEYS = [...SIDES, "window"];
const BUTTON_IDS = ["save", "again", "skip"];
const POLL_INTERVAL_MS = 5000;
const LABEL_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const MODES = ["off", "requested", "showing"];
const IN_CONTACT = ["seen", "paired"];
const STATUS_TEXT = {
  waiting: "calibration_waiting",
  requested: "calibration_requested",
  showing: "calibration_showing",
  ended: "calibration_ended",
};
// The notices a failed or refused request can leave, each worded as calibration_<name>.
const HOLD_NOTICES = ["held_off", "held_quiet", "held_battery", "held_photo"];
const REFUSAL_TEXT = {
  window_too_small: "calibration_refusal_too_small",
  outside_panel: "calibration_refusal_outside",
};
const SUMMARY_TEXT = {
  skipped: "calibration_skipped",
  not_needed: "calibration_not_needed",
};
// The answers after which asking again at the next poll can succeed.
const RETRYABLE = [0, 429, 503];

/**
 * Attach the photo reader to `block` and the four `fields`; a promise of the function that
 * detaches it (or null). The module is loaded the first time it is needed, so a page whose
 * frame takes no window never fetches the reader.
 */
function attachPhotoReader(block, fields) {
  return import(PHOTO_MODULE).then((module) => module.attachPhotoReader(block, fields));
}

/** `template` with each %s or %d replaced, in order, by the next value. */
function fill(template, values) {
  let index = 0;
  return String(template).replace(/%[sd]/g, () => (index < values.length ? String(values[index++]) : ""));
}

// ---------------------------------------------------------------------------
// The state model: where the frame stands, as a function of what was answered.

/**
 * The calibration step's states. Fed with the server's answers and the
 * administrator's choices, it says one of waiting (the frame has not made
 * contact), requested (it has, and shows the screen at its next wake),
 * showing, ended (the screen was asked for and is over), or one of the
 * terminal saved, skipped and not_needed, which nothing leaves.
 */
export function createCalibrationModel() {
  let takesWindow = null;
  let contact = false;
  let mode = "off";
  let until = null;
  let asked = false;
  let terminal = null;
  let margins = null;
  let typeMargins = null;

  function state() {
    if (terminal !== null) return terminal;
    if (mode === "showing") return "showing";
    if (mode === "requested") return contact ? "requested" : "waiting";
    if (asked) return "ended";
    // Nothing asked yet (or Run again just pressed): a frame in contact is about to be asked.
    return contact ? "requested" : "waiting";
  }

  const settle = (word) => {
    if (terminal === null) terminal = word;
  };

  return {
    snapshot() {
      return {
        state: state(), until, takesWindow, contact, margins, typeMargins, asked,
      };
    },
    /** What the state route answered. A screen already asked for (by anyone) counts as asked. */
    read(answer) {
      if (terminal !== null) return;
      if (answer.takes_window === false) {
        takesWindow = false;
        settle("not_needed");
        return;
      }
      takesWindow = true;
      mode = MODES.includes(answer.mode) ? answer.mode : "off";
      until = Number.isInteger(answer.until) ? answer.until : null;
      if (mode !== "off") asked = true;
      margins = Array.isArray(answer.margins) ? answer.margins : null;
      typeMargins = Array.isArray(answer.type_margins) ? answer.type_margins : null;
    },
    contact(reached) {
      if (terminal === null && reached) contact = true;
    },
    /** What the route answered to a start: the screen is asked for. */
    started(answer) {
      if (terminal !== null) return;
      mode = MODES.includes(answer.mode) ? answer.mode : "requested";
      until = Number.isInteger(answer.until) ? answer.until : null;
      asked = true;
    },
    /** A start the route refused: nothing is asked for and nothing is waited for. */
    refused() {
      if (terminal !== null) return;
      mode = "off";
      until = null;
      asked = true;
    },
    /** Run again after the screen ended. */
    runAgain() {
      if (terminal !== null) return;
      mode = "off";
      until = null;
      asked = false;
    },
    saved(counts) {
      if (terminal !== null) return;
      margins = counts;
      terminal = "saved";
    },
    skip() {
      settle("skipped");
    },
    notNeeded() {
      takesWindow = false;
      settle("not_needed");
    },
  };
}

// ---------------------------------------------------------------------------
// The step's elements, written only when a value changed.

function createView(doc) {
  const step = doc.querySelector(STEP_SELECTOR);
  if (!step) throw new Error("the calibration step is not on this page");
  const byId = (id) => doc.getElementById(ID_PREFIX + id);
  const written = new Map();
  const first = new Map();

  const kinds = {
    text: [(element) => element.textContent, (element, value) => { element.textContent = value; }],
    hidden: [(element) => element.hidden, (element, value) => { element.hidden = value; }],
    disabled: [(element) => element.disabled, (element, value) => { element.disabled = value; }],
    value: [(element) => element.value, (element, value) => { element.value = value; }],
    attribute: [
      (element, name) => element.getAttribute(name),
      (element, value, name) => {
        if (value === null) element.removeAttribute(name);
        else element.setAttribute(name, value);
      }],
  };

  /** Write `value` to a property of `element` when it is not what was written last. */
  function put(element, kind, value, name) {
    const key = kind + ":" + (name || "");
    if (!written.has(element)) written.set(element, new Map());
    if (!first.has(element)) first.set(element, new Map());
    const last = written.get(element);
    if (last.has(key) && last.get(key) === value) return;
    const [read, write] = kinds[kind];
    if (!first.get(element).has(key)) first.get(element).set(key, [kind, name, read(element, name)]);
    last.set(key, value);
    write(element, value, name);
  }

  const text = (element, value) => put(element, "text", value);
  const hide = (element, hidden) => put(element, "hidden", hidden);
  const attr = (element, name, value) => put(element, "attribute", value, name);
  const field = (side) => byId(side);

  /** A line that is shown only when it has words. */
  function line(element, words) {
    text(element, words);
    hide(element, words === "");
  }

  return {
    step,
    byId,
    /** Draw `view` (see describe) for the step in `view.state`. */
    show(view) {
      attr(step, "data-calibration-state", view.state);
      line(byId("status"), view.status);
      hide(byId("later"), !view.later);
      line(byId("notice"), view.notice);
      REFUSAL_KEYS.forEach((key) => {
        const words = view.refusals[key] || "";
        line(byId(key + "-error"), words);
        if (SIDES.includes(key)) {
          attr(field(key), "aria-invalid", words === "" ? null : "true");
          attr(field(key), "aria-describedby", words === "" ? null : ID_PREFIX + key + "-error");
        }
      });
      BUTTON_IDS.forEach((id) => {
        const button = view.buttons[id];
        hide(byId(id), button.hidden);
        put(byId(id), "disabled", button.disabled);
      });
    },
    /** The step is the one being worked on. */
    reach() {
      attr(step, "data-reached", "true");
      attr(step, "data-step-state", "current");
      attr(step, "aria-current", "step");
    },
    /** The step ended: one collapsed line, no buttons. */
    collapse(state, summary) {
      attr(step, "data-calibration-state", state);
      attr(step, "data-step-state", "done");
      attr(step, "aria-current", null);
      text(byId("summary"), summary);
      BUTTON_IDS.forEach((id) => hide(byId(id), true));
    },
    values() {
      return Object.fromEntries(SIDES.map((side) => [side, field(side).value]));
    },
    /** The photo block of the step and the four fields it fills; null when the page has none. */
    photo() {
      const block = step.querySelector(PHOTO_BLOCK);
      if (!block) return null;
      return { block, fields: Object.fromEntries(SIDES.map((side) => [side, field(side)])) };
    },
    /** Put `counts` in the four fields when nothing was typed in any of them. */
    prefill(counts) {
      if (!Array.isArray(counts) || counts.length !== SIDES.length) return;
      if (SIDES.some((side) => field(side).value !== "")) return;
      SIDES.forEach((side, index) => put(field(side), "value", String(counts[index])));
    },
    /** Put every property this view wrote back to what it was before. */
    reset() {
      SIDES.forEach((side) => { field(side).value = ""; });
      first.forEach((props, element) => {
        props.forEach(([kind, name, value]) => kinds[kind][1](element, value, name));
      });
      first.clear();
      written.clear();
    },
  };
}

// ---------------------------------------------------------------------------

/** What the step shows for one snapshot and the run's own notes. */
function describe(snapshot, run, text) {
  const state = snapshot.state;
  const noticeText = run.notice ? text("calibration_" + run.notice) : "";
  return {
    state,
    // A refused start says why in the notice; the sentence about an ended screen would mislead.
    status: state === "ended" && noticeText !== "" ? "" : text(STATUS_TEXT[state]),
    later: state === "waiting",
    notice: noticeText,
    refusals: run.refusals,
    buttons: {
      save: { hidden: false, disabled: run.busy },
      again: { hidden: state !== "ended", disabled: run.busy },
      skip: { hidden: false, disabled: false },
    },
  };
}

function answerOf(reply) {
  return reply && reply.body && typeof reply.body === "object" ? reply.body : {};
}

/** The notice a refused or failed reply leaves, as a name worded calibration_<name>. */
function noticeOf(reply) {
  const code = answerOf(reply).error;
  if (reply.status === 429) return "throttled";
  if (code === "unknown_frame") return "unknown_frame";
  if (HOLD_NOTICES.includes(code)) return code;
  return "unavailable";
}

/**
 * The calibration step controller. Options: texts (the page's script texts),
 * urls and host (see the header), root (the document holding the step; default
 * the page's) and pollMs (the poll interval; default five seconds). Returns
 * { begin(labelId), finish(options), destroy() }.
 */
export function createCalibrationStep(options) {
  const host = options.host;
  const texts = options.texts || {};
  const urls = options.urls || {};
  const doc = options.root || document;
  const pollMs = Number.isFinite(options.pollMs) ? options.pollMs : POLL_INTERVAL_MS;
  const attachPhoto = typeof options.attachPhoto === "function" ? options.attachPhoto : attachPhotoReader;
  const view = createView(doc);
  const text = (key) => (typeof texts[key] === "string" ? texts[key] : "");
  let run = null;

  const live = (mine) => run === mine && !mine.finished;

  function render(mine) {
    view.show(describe(mine.model.snapshot(), mine, text));
  }

  function clearTimer(mine) {
    if (mine.timer === null) return;
    const handle = mine.timer;
    mine.timer = null;
    host.clearTimer(handle);
  }

  /** The one cleanup every way out goes through. Safe to repeat. */
  function release(mine) {
    mine.finished = true;
    clearTimer(mine);
    mine.busy = false;
    if (mine.detachPhoto) {
      const detach = mine.detachPhoto;
      mine.detachPhoto = null;
      detach();
    }
  }

  /** Attach the photo reader to the step's block, once per run, unless the run is over by then. */
  function openPhoto(mine) {
    const photo = view.photo();
    if (mine.photoOpened || !photo) return;
    mine.photoOpened = true;
    Promise.resolve().then(() => attachPhoto(photo.block, photo.fields)).then((detach) => {
      if (typeof detach !== "function") return;
      if (mine.finished) detach();
      else mine.detachPhoto = detach;
    }).catch(() => {
      // Without the reader the four fields are typed, as they always can be.
    });
  }

  /** Ask the host for `send()`; null when the run is over, a status 0 reply when the network failed. */
  async function ask(mine, send) {
    if (!live(mine)) return null;
    let reply;
    try {
      reply = await send();
    } catch (error) {
      reply = { status: 0, body: null };
    }
    return live(mine) ? (reply || { status: 0, body: null }) : null;
  }

  const getState = (mine) => ask(mine, () => host.get(urls.calibrationPrefix + mine.label));
  const postAction = (mine, fields, options) => ask(mine, () => host.post(
    urls.calibrationUrl, { label_id: mine.label, ...fields }, options));

  /** End the step: one collapsed line, and the report to the host. */
  function conclude(mine, state, summary, report) {
    release(mine);
    render(mine);
    view.collapse(state, summary);
    try {
      host.result(report);
    } catch (error) {
      // What the host does with the report is its own affair.
    }
  }

  function concludeNotNeeded(mine) {
    mine.model.notNeeded();
    conclude(mine, "not_needed", text(SUMMARY_TEXT.not_needed), { outcome: "not_needed" });
  }

  async function readContact(mine) {
    if (!urls.statusPrefix || mine.model.snapshot().contact) return;
    const reply = await ask(mine, () => host.get(urls.statusPrefix + mine.label));
    if (reply && reply.status === 200 && IN_CONTACT.includes(answerOf(reply).state)) {
      mine.model.contact(true);
    }
  }

  /** Read the state route. True when the answer was read. */
  async function refresh(mine) {
    const epoch = mine.epoch;
    const reply = await getState(mine);
    if (!reply || epoch !== mine.epoch) return false;
    if (reply.status !== 200) {
      mine.notice = noticeOf(reply);
      return false;
    }
    mine.notice = "";
    mine.model.read(answerOf(reply));
    const snapshot = mine.model.snapshot();
    if (snapshot.takesWindow === false) {
      concludeNotNeeded(mine);
      return false;
    }
    view.prefill(snapshot.margins || snapshot.typeMargins);
    openPhoto(mine);
    return true;
  }

  /** Ask for the calibration screen. */
  async function requestScreen(mine) {
    mine.epoch += 1;
    mine.starting = postAction(mine, { action: "start" });
    const reply = await mine.starting;
    mine.starting = null;
    if (!reply) return;
    const code = answerOf(reply).error;
    if (reply.status === 200) {
      mine.notice = "";
      mine.model.started(answerOf(reply));
    } else if (code === "whole_screen") {
      concludeNotNeeded(mine);
      return;
    } else {
      mine.notice = noticeOf(reply);
      if (!RETRYABLE.includes(reply.status)) mine.model.refused();
    }
    mine.epoch += 1;
  }

  async function tick(mine) {
    if (!live(mine) || mine.polling) return;
    mine.polling = true;
    try {
      const read = await refresh(mine);
      if (read && live(mine)) {
        await readContact(mine);
        if (live(mine) && !mine.model.snapshot().asked) await requestScreen(mine);
      }
    } finally {
      mine.polling = false;
    }
    if (!live(mine)) return;
    render(mine);
    schedule(mine);
  }

  /** Poll again unless the step has nothing more to wait for. */
  function schedule(mine) {
    if (mine.timer !== null || !live(mine)) return;
    if (mine.model.snapshot().state === "ended") return;
    mine.timer = host.setTimer(() => {
      mine.timer = null;
      tick(mine);
    }, pollMs);
  }

  async function save() {
    const mine = run;
    if (!mine || mine.finished || mine.busy) return;
    mine.busy = true;
    mine.notice = "";
    mine.refusals = {};
    render(mine);
    const reply = await postAction(mine, { action: "save", ...view.values() });
    if (!reply) return;
    mine.busy = false;
    const answer = answerOf(reply);
    const counts = Array.isArray(answer.margins) ? answer.margins : [];
    if (reply.status === 200 && counts.length === SIDES.length && counts.every(Number.isInteger)) {
      mine.model.saved(counts);
      conclude(mine, "saved", fill(text("calibration_saved"), counts), { outcome: "saved", margins: counts });
      return;
    }
    if (answer.error === "whole_screen") {
      concludeNotNeeded(mine);
      return;
    }
    refuse(mine, reply);
    render(mine);
  }

  /** Show why a save was refused: by field when the route says so. */
  function refuse(mine, reply) {
    const answer = answerOf(reply);
    const fields = reply.status === 400 && answer.error === "invalid_fields" && answer.fields
      && typeof answer.fields === "object" ? answer.fields : null;
    if (fields) {
      REFUSAL_KEYS.forEach((key) => {
        const words = refusalText(key, fields[key]);
        if (words) mine.refusals[key] = words;
      });
    }
    if (Object.keys(mine.refusals).length === 0) mine.notice = noticeOf(reply);
  }

  function refusalText(key, code) {
    if (code === "range" && SIDES.includes(key)) {
      return fill(text("calibration_refusal_range"), [text("calibration_" + key)]);
    }
    return REFUSAL_TEXT[code] ? text(REFUSAL_TEXT[code]) : "";
  }

  /** Run again: ask for the screen once more after it ended. */
  async function runAgain() {
    const mine = run;
    if (!mine || mine.finished || mine.busy) return;
    if (mine.model.snapshot().state !== "ended") return;
    mine.busy = true;
    mine.model.runAgain();
    mine.notice = "";
    render(mine);
    await requestScreen(mine);
    if (!live(mine)) return;
    mine.busy = false;
    render(mine);
    schedule(mine);
  }

  /** End the screen on the server, once, after any start still on its way. */
  function endScreen(mine, options) {
    if (mine.finishSent || (!mine.model.snapshot().asked && !mine.starting)) return Promise.resolve();
    mine.finishSent = true;
    const send = () => host.post(
      urls.calibrationUrl, { label_id: mine.label, action: "finish" }, options).catch(() => null);
    const waiting = options && options.keepalive ? null : mine.starting;
    return waiting ? waiting.then(send, send) : send();
  }

  function skip() {
    const mine = run;
    if (!mine || mine.finished) return;
    mine.model.skip();
    const ended = endScreen(mine, null);
    conclude(mine, "skipped", text(SUMMARY_TEXT.skipped), { outcome: "skipped" });
    return ended;
  }

  function begin(labelId) {
    destroy();
    const mine = {
      label: LABEL_ID.test(labelId || "") ? labelId : "",
      model: createCalibrationModel(),
      timer: null, polling: false, busy: false, finished: false,
      starting: null, finishSent: false, epoch: 0, notice: "", refusals: {},
      detachPhoto: null, photoOpened: false,
    };
    run = mine;
    view.reach();
    if (mine.label === "") {
      mine.notice = "unknown_frame";
      render(mine);
      return;
    }
    render(mine);
    tick(mine);
  }

  /** End the calibration screen on the server (keepalive when the page is going away). */
  function finish(options) {
    const mine = run;
    if (!mine || mine.finished) return Promise.resolve();
    return endScreen(mine, options);
  }

  function destroy() {
    const mine = run;
    run = null;
    if (!mine) return;
    release(mine);
    view.reset();
  }

  view.step.addEventListener("click", (event) => {
    const button = event.target instanceof Element ? event.target.closest("button") : null;
    if (!button || button.disabled) return;
    const actions = {
      [ID_PREFIX + "save"]: save,
      [ID_PREFIX + "skip"]: skip,
      [ID_PREFIX + "again"]: runAgain,
    };
    if (actions[button.id]) actions[button.id]();
  });

  return { begin, finish, destroy };
}
