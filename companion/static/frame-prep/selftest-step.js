/*
 * SkyPane companion - frame-prep/selftest-step.js.
 *
 * The behaviour of the self-test step of Prepare a frame (and of Reset a
 * frame): it renders the state model of selftest.js into the step's markup,
 * runs the three ways on (Run the self-test again, Continue anyway, Skip) and
 * reports how the step ended. It is a module of its own over an injected host,
 * so it can be proven before a page uses it.
 *
 * What it writes. Only fixed words from the page's configuration, the bounded
 * numbers of the model's snapshot, and attributes with fixed values, always
 * through textContent, hidden, disabled and attribute writes. Nothing the
 * frame printed ever reaches it: the model keeps no console text, and this
 * module never sees any beyond handing each chunk to the model. Nothing is
 * kept in storage, a request or the details-for-support log. What changed
 * since the last render is the only thing written, so a frame that repeats its
 * block causes no write and the status line stays quiet for a screen reader.
 *
 * The host (all members required except where noted):
 *   now()                       the clock, in milliseconds
 *   setTimer(callback, ms)      a timer handle; clearTimer(handle) cancels it
 *   listen(options)             start reading the frame's console. options has
 *                               onText(text) and onState(state) (and windowMs
 *                               and intervalMs when this module was given
 *                               them). Returns a stop function, an object with
 *                               stop(), or a promise of either.
 *   rewriteNvs(address, accept) rewrite the frame's main settings area so its
 *                               first start repeats. The host connects to the
 *                               chip on the port, calls accept(chipAddress)
 *                               and writes only when it answered true. Answers
 *                               "done", "wrong_frame", "no_port" or
 *                               "write_failed"; anything else, or a throw,
 *                               counts as "write_failed". On "done" the chip
 *                               has been restarted and listen() can open its
 *                               console again.
 *   result(report)              the one outward channel, called once when the
 *                               step ends: { outcome, checks } with outcome
 *                               one of passed, confirmed, failed, skipped,
 *                               not_reported, lost and checks { wifi, battery,
 *                               display } each one of ok, failed, confirmed,
 *                               unknown. Words only, no number, no text.
 *
 * The page names the first check "network" in its ids and texts; the model and
 * the report call it "wifi". Outcomes passed, confirmed and failed carry a
 * complete result (each word ok, failed or, for a failed check the
 * administrator confirmed by name, confirmed); skipped, not_reported and lost
 * carry none, so all three words are unknown. A step that is only abandoned
 * (destroy, or the page being hidden) reports nothing.
 *
 * The address of the frame that was just registered is kept only to compare
 * with the chip a re-run would write to: a re-run is refused, writing nothing,
 * for any other address. It is held in memory for the life of one run and
 * dropped by every way out.
 */
import { createSelfTest } from "./selftest.js";

const STEP_SELECTOR = '[data-prepare-step="selftest"]';
const ID_PREFIX = "prepare-selftest-";
const CHECKS = ["wifi", "battery", "display"];
const ROW_ID = { wifi: "network", battery: "battery", display: "display" };
const NAME_TEXT = { wifi: "check_network", battery: "check_battery", display: "check_display" };
const BUTTON_IDS = ["again", "anyway", "skip", "done", "continue", "back"];

// The buttons each state offers. Failed while confirming offers two others.
const STATE_BUTTONS = {
  waiting: ["skip"],
  running: ["skip"],
  passed: ["done"],
  failed: ["again", "anyway", "skip"],
  not_reported: ["again", "done"],
  lost: ["again", "skip"],
  skipped: [],
};
const CONFIRMING_BUTTONS = ["continue", "back"];
const STATUS_TEXT = {
  waiting: "selftest_waiting",
  running: "selftest_running",
  passed: "selftest_passed",
  failed: "selftest_failed",
};
const NOTE_TEXT = { not_reported: "selftest_not_reported", lost: "selftest_device_lost" };
const NOTICE_TEXT = {
  wrong_frame: "selftest_wrong_frame",
  no_port: "selftest_no_port",
  write_failed: "selftest_rewrite_failed",
};
const SUMMARY_TEXT = {
  passed: "selftest_passed",
  failed: "selftest_failed",
  skipped: "selftest_skipped",
  not_reported: "res_none",
  lost: "res_none",
};
const WORD_OF_VERDICT = { ok: "ck_ok", failed: "ck_fail" };
const NO_RESULT_OUTCOMES = ["skipped", "not_reported", "lost"];

/** `template` with each %s replaced, in order, by the next value (no other change). */
function fill(template, values) {
  const parts = String(template).split("%s");
  let text = parts[0];
  for (let index = 1; index < parts.length; index += 1) {
    text += (index - 1 < values.length ? values[index - 1] : "") + parts[index];
  }
  return text;
}

/** A whole-number formatter for the page language, without digit grouping. */
function numberFormatter(language) {
  const options = { useGrouping: false, maximumFractionDigits: 0 };
  let format;
  try {
    format = new Intl.NumberFormat(language || undefined, options);
  } catch (error) {
    format = new Intl.NumberFormat(undefined, options);
  }
  return (value) => format.format(value);
}

/** A chip address without its case, colons, hyphens and spaces. */
function normalizeAddress(address) {
  return typeof address === "string" ? address.toLowerCase().replace(/[\s:-]/g, "") : "";
}

// ---------------------------------------------------------------------------
// What each row and the whole step show, as a function of the snapshot.

function describeRows(snapshot, text, number) {
  const signal = (value) => (value < 0 ? "-" : "") + number(Math.abs(value));
  const pendingWord = snapshot.state === "waiting" ? "ck_wait" : "ck_run";
  const pendingDetail = snapshot.state === "waiting" ? "res_waiting" : "res_pending";
  const details = {
    wifi: (record) => {
      if (record.count === 0 || record.best === null) return text("res_network_fail");
      if (record.count === 1) return fill(text("res_network_one"), [signal(record.best)]);
      return fill(text("res_network_ok"), [number(record.count), signal(record.best)]);
    },
    battery: (record) => (record.verdict === "ok"
      ? fill(text("res_battery_ok"), [number(record.millivolts), text("verdict_voltage_plausible")])
      : text("res_battery_fail")),
    display: (record) => {
      if (record.verdict === "ok") return text("res_display_ok");
      const reasons = { init: "res_display_init", timeout: "res_display_timeout", busy: "res_display_busy" };
      return text(reasons[record.reason] || "res_display_fail");
    },
  };
  const live = snapshot.state === "waiting" || snapshot.state === "running";
  return CHECKS.map((name) => {
    const record = snapshot.checks[name];
    if (record.verdict === "ok" || record.verdict === "failed") {
      return { check: name, verdict: record.verdict, word: text(WORD_OF_VERDICT[record.verdict]),
               detail: details[name](record) };
    }
    if (live) {
      return { check: name, verdict: "pending", word: text(pendingWord), detail: text(pendingDetail) };
    }
    return { check: name, verdict: "unknown", word: text("ck_none"), detail: text("res_none") };
  });
}

function describeButtons(snapshot, run, allConfirmed) {
  const confirming = run.confirming && snapshot.state === "failed";
  const shown = confirming ? CONFIRMING_BUTTONS : STATE_BUTTONS[snapshot.state];
  return BUTTON_IDS.map((id) => ({
    id,
    hidden: !shown.includes(id),
    disabled: run.busy || (id === "continue" && !allConfirmed),
  }));
}

/**
 * Everything the step shows for one snapshot. `run` holds what is not in the
 * model: whether the administrator is confirming, which checks are confirmed,
 * a notice after a failed re-run and whether a re-run is under way.
 */
function describe(snapshot, run, text, number) {
  const state = snapshot.state;
  const confirming = run.confirming && state === "failed";
  const failedNames = snapshot.failedChecks.map((item) => item.check);
  const allConfirmed = failedNames.every((name) => run.confirmed.has(name));
  const notice = run.notice ? text(NOTICE_TEXT[run.notice]) : "";
  const rows = describeRows(snapshot, text, number);
  rows.forEach((row) => {
    const asked = confirming && row.verdict === "failed";
    const done = asked && run.confirmed.has(row.check);
    row.slot = !asked ? "" : done ? "done" : "button";
  });
  const noteKey = NOTE_TEXT[state];
  return {
    state,
    status: STATUS_TEXT[state] && !confirming ? text(STATUS_TEXT[state]) : null,
    sub: state === "waiting" ? text("selftest_waiting_sub") : null,
    note: noteKey ? (notice || text(noteKey)) : null,
    alert: state === "failed" && !confirming
      ? { title: text("selftest_failed"), text: notice || text("selftest_failed_text") } : null,
    confirm: confirming,
    rows: state === "not_reported" ? null : rows,
    buttons: describeButtons(snapshot, run, allConfirmed),
  };
}

// ---------------------------------------------------------------------------
// The step's elements, written only when a value changed.

function createView(doc) {
  const step = doc.querySelector(STEP_SELECTOR);
  if (!step) throw new Error("the self-test step is not on this page");
  const byId = (id) => doc.getElementById(ID_PREFIX + id);
  const written = new Map();
  const first = new Map();

  const kinds = {
    text: [(element) => element.textContent, (element, value) => { element.textContent = value; }],
    hidden: [(element) => element.hidden, (element, value) => { element.hidden = value; }],
    disabled: [(element) => element.disabled, (element, value) => { element.disabled = value; }],
    attribute: [
      (element, name) => element.getAttribute(name),
      (element, value, name) => {
        if (value === null) element.removeAttribute(name);
        else element.setAttribute(name, value);
      }],
    verdict: [(element) => element.dataset.verdict, (element, value) => { element.dataset.verdict = value; }],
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

  const text = (element, value) => put(element, "text", value === null ? "" : value);
  const hide = (element, hidden) => put(element, "hidden", hidden);
  const attr = (element, name, value) => put(element, "attribute", value, name);

  function row(name) {
    const element = byId(ROW_ID[name]);
    return {
      element,
      word: element.querySelector(".prepare-check__word"),
      detail: element.querySelector(".prepare-check__detail"),
      slot: element.querySelector("[data-confirm-slot]"),
    };
  }
  const rows = Object.fromEntries(CHECKS.map((name) => [name, row(name)]));
  const slots = new Map();

  function fillSlot(name, kind, label) {
    const slot = rows[name].slot;
    const key = kind === "" ? "|" : kind + "|" + label;
    if (slots.get(name) === key) return;
    slots.set(name, key);
    slot.textContent = "";
    if (kind === "") return;
    const holder = doc.createElement(kind === "button" ? "button" : "span");
    if (kind === "button") {
      holder.type = "button";
      holder.className = "btn btn--secondary";
      holder.dataset.confirm = name;
    } else {
      holder.className = "prepare-confirmed";
    }
    holder.textContent = label;
    slot.appendChild(holder);
  }

  function applyRows(rowsView, confirmedText, confirmLabel) {
    hide(byId("checks"), rowsView === null);
    if (rowsView === null) return;
    rowsView.forEach((item) => {
      const parts = rows[item.check];
      put(parts.element, "verdict", item.verdict);
      text(parts.word, item.word);
      text(parts.detail, item.detail);
      hide(parts.slot, item.slot === "");
      fillSlot(item.check, item.slot, item.slot === "done" ? confirmedText : confirmLabel(item.check));
    });
  }

  return {
    step,
    byId,
    /** Draw `view` (see describe) for a step in `view.state`. */
    show(view, confirmedText, confirmLabel) {
      attr(step, "data-selftest-state", view.state);
      text(byId("headline"), view.status);
      hide(byId("status"), view.status === null);
      text(byId("sub"), view.sub);
      hide(byId("sub"), view.sub === null);
      text(byId("note-text"), view.note);
      hide(byId("note"), view.note === null);
      text(byId("alert-title"), view.alert && view.alert.title);
      text(byId("alert-text"), view.alert && view.alert.text);
      hide(byId("alert"), view.alert === null);
      hide(byId("confirm"), !view.confirm);
      applyRows(view.rows, confirmedText, confirmLabel);
      view.buttons.forEach((button) => {
        hide(byId(button.id), button.hidden);
        put(byId(button.id), "disabled", button.disabled);
      });
    },
    /** The step is the one being worked on. */
    reach() {
      attr(step, "data-reached", "true");
      attr(step, "data-step-state", "current");
      attr(step, "aria-current", "step");
    },
    /** The step ended: one collapsed line, no buttons. */
    collapse(summary) {
      attr(step, "data-step-state", "done");
      attr(step, "aria-current", null);
      text(byId("summary"), summary);
      BUTTON_IDS.forEach((id) => hide(byId(id), true));
    },
    /** Put every property this view wrote back to what it was before. */
    reset() {
      first.forEach((props, element) => {
        props.forEach(([kind, name, value]) => kinds[kind][1](element, value, name));
      });
      first.clear();
      written.clear();
      slots.clear();
      CHECKS.forEach((name) => { rows[name].slot.textContent = ""; });
    },
    focus(element) {
      if (element && typeof element.focus === "function") element.focus();
    },
    firstConfirmButton() {
      return step.querySelector("[data-confirm]");
    },
  };
}

// ---------------------------------------------------------------------------

function wordsOf(snapshot, run, outcome) {
  const words = {};
  CHECKS.forEach((name) => {
    const verdict = snapshot.checks[name].verdict;
    if (NO_RESULT_OUTCOMES.includes(outcome) || (verdict !== "ok" && verdict !== "failed")) {
      words[name] = "unknown";
    } else if (verdict === "failed" && outcome === "confirmed" && run.confirmed.has(name)) {
      words[name] = "confirmed";
    } else {
      words[name] = verdict;
    }
  });
  return words;
}

/** How a step that is left in `state` is reported (confirmed is chosen by Continue). */
function outcomeOf(state) {
  if (state === "passed" || state === "failed" || state === "not_reported" || state === "lost") {
    return state;
  }
  return "skipped";
}

function stopListener(listener) {
  if (!listener) return;
  listener.stopped = true;
  const stop = listener.stop;
  listener.stop = null;
  if (typeof stop !== "function") return;
  try {
    stop();
  } catch (error) {
    // The reader closes its own port; nothing more can be done here.
  }
}

/**
 * The step 4 controller. Options: texts (the page's script texts), host (see
 * the header), root (the document holding the step; default the page's),
 * language (for numbers; default the document's), listenWindowMs and
 * listenIntervalMs (passed to host.listen when given) and model (options of
 * createSelfTest). Returns { begin(address), skip(), done(), destroy() }.
 */
export function createSelfTestStep(options) {
  const host = options.host;
  const texts = options.texts || {};
  const doc = options.root || document;
  const win = doc.defaultView || window;
  const view = createView(doc);
  const number = numberFormatter(options.language || doc.documentElement.lang);
  const text = (key) => (typeof texts[key] === "string" ? texts[key] : "");
  let run = null;

  const confirmLabel = (name) => fill(text("selftest_confirm_btn"), [text(NAME_TEXT[name])]);
  const live = (mine) => run === mine && !mine.finished;

  function render() {
    view.show(describe(run.model.snapshot(), run, text, number), text("selftest_confirmed"), confirmLabel);
  }

  function clearTimer(mine) {
    if (mine.timer === null) return;
    const handle = mine.timer;
    mine.timer = null;
    mine.deadline = null;
    host.clearTimer(handle);
  }

  function schedule(mine) {
    const deadline = mine.model.nextDeadline();
    if (mine.timer !== null && mine.deadline === deadline) return;
    clearTimer(mine);
    mine.deadline = deadline;
    if (deadline === null) return;
    mine.timer = host.setTimer(() => {
      mine.timer = null;
      if (live(mine)) settle(mine, () => mine.model.tick(host.now()));
    }, Math.max(0, deadline - host.now()));
  }

  /** Apply a change to the model, then draw it, keep the one timer on the deadline
   * and stop reading once the model has an answer. */
  function settle(mine, change) {
    change();
    const state = mine.model.snapshot().state;
    if (state !== "waiting" && state !== "running") {
      stopListener(mine.listener);
      clearTimer(mine);
    } else {
      schedule(mine);
    }
    render();
  }

  function listenAgain(mine) {
    const listener = { stopped: false, stop: null };
    mine.listener = listener;
    const current = () => live(mine) && mine.listener === listener && !listener.stopped;
    const settings = {
      onText: (chunk) => {
        if (current()) settle(mine, () => mine.model.feed(chunk, host.now()));
      },
      onState: (state) => {
        if (!current()) return;
        if (state === "open") settle(mine, () => mine.model.opened(host.now()));
        else if (state === "lost") settle(mine, () => mine.model.readerLost(host.now()));
        else if (state === "gone") settle(mine, () => mine.model.readerGone(host.now()));
      },
    };
    if (Number.isFinite(options.listenWindowMs)) settings.windowMs = options.listenWindowMs;
    if (Number.isFinite(options.listenIntervalMs)) settings.intervalMs = options.listenIntervalMs;
    const attach = (handle) => {
      const stop = typeof handle === "function" ? handle
        : handle && typeof handle.stop === "function" ? () => handle.stop() : null;
      listener.stop = stop;
      if (listener.stopped) stopListener(listener);
    };
    try {
      const started = host.listen(settings);
      if (started && typeof started.then === "function") {
        started.then(attach, () => {
          if (current()) settle(mine, () => mine.model.readerGone(host.now()));
        });
      } else {
        attach(started);
      }
    } catch (error) {
      settle(mine, () => mine.model.readerGone(host.now()));
    }
  }

  /** The one cleanup every way out goes through. Safe to repeat. */
  function release(mine) {
    mine.finished = true;
    stopListener(mine.listener);
    clearTimer(mine);
    mine.address = "";
    mine.confirmed.clear();
    mine.confirming = false;
    mine.busy = false;
    win.removeEventListener("pagehide", mine.onHide);
  }

  function finish(outcome) {
    const mine = run;
    if (!mine || mine.finished) return;
    const snapshot = mine.model.snapshot();
    const words = wordsOf(snapshot, mine, outcome);
    release(mine);
    view.show(describe(snapshot, mine, text, number), text("selftest_confirmed"), confirmLabel);
    view.collapse(text(SUMMARY_TEXT[snapshot.state]));
    try {
      host.result({ outcome, checks: words });
    } catch (error) {
      // What the host does with the report is its own affair.
    }
  }

  function begin(address) {
    destroy();
    const mine = {
      model: createSelfTest(options.model),
      address: normalizeAddress(address),
      listener: null,
      timer: null,
      deadline: null,
      confirmed: new Set(),
      confirming: false,
      busy: false,
      notice: "",
      finished: false,
      onHide: null,
    };
    mine.onHide = () => destroy();
    win.addEventListener("pagehide", mine.onHide);
    run = mine;
    view.reach();
    render();
    listenAgain(mine);
  }

  function destroy() {
    const mine = run;
    run = null;
    if (!mine) return;
    release(mine);
    view.reset();
  }

  function skip() {
    const mine = run;
    if (!mine || mine.finished) return;
    const state = mine.model.snapshot().state;
    if (state === "waiting" || state === "running") mine.model.skip();
    finish(outcomeOf(mine.model.snapshot().state));
  }

  function done() {
    const mine = run;
    if (!mine || mine.finished) return;
    const state = mine.model.snapshot().state;
    if (state === "passed" || state === "not_reported") finish(state);
  }

  function proceed() {
    const mine = run;
    if (!mine || mine.finished || !mine.confirming) return;
    const snapshot = mine.model.snapshot();
    if (snapshot.state !== "failed") return;
    if (!snapshot.failedChecks.every((item) => mine.confirmed.has(item.check))) return;
    finish("confirmed");
  }

  function enterConfirming() {
    const mine = run;
    if (!mine || mine.finished || mine.busy || mine.model.snapshot().state !== "failed") return;
    mine.confirming = true;
    mine.confirmed.clear();
    mine.notice = "";
    render();
    view.focus(view.firstConfirmButton());
  }

  function leaveConfirming() {
    const mine = run;
    if (!mine || mine.finished) return;
    mine.confirming = false;
    mine.confirmed.clear();
    render();
    view.focus(view.byId("anyway"));
  }

  function confirmCheck(name) {
    const mine = run;
    if (!mine || mine.finished || !mine.confirming || mine.busy) return;
    if (!mine.model.snapshot().failedChecks.some((item) => item.check === name)) return;
    mine.confirmed.add(name);
    render();
    const next = view.firstConfirmButton();
    view.focus(next || view.byId("continue"));
  }

  async function runAgain() {
    const mine = run;
    if (!mine || mine.finished || mine.busy || !mine.model.snapshot().canRerun) return;
    mine.busy = true;
    mine.confirming = false;
    mine.confirmed.clear();
    mine.notice = "";
    stopListener(mine.listener);
    clearTimer(mine);
    render();
    let refused = false;
    const accept = (chipAddress) => {
      const same = mine.address !== "" && normalizeAddress(chipAddress) === mine.address;
      if (!same) refused = true;
      return same;
    };
    let answer;
    try {
      answer = await host.rewriteNvs(mine.address, accept);
    } catch (error) {
      answer = "write_failed";
    }
    if (!live(mine)) return;
    mine.busy = false;
    if (refused) answer = "wrong_frame";
    if (answer === "done") {
      settle(mine, () => mine.model.rerun(host.now()));
      listenAgain(mine);
      return;
    }
    mine.notice = NOTICE_TEXT[answer] ? answer : "write_failed";
    render();
  }

  view.step.addEventListener("click", (event) => {
    const button = event.target instanceof Element ? event.target.closest("button") : null;
    if (!button || button.disabled) return;
    if (button.dataset.confirm) {
      confirmCheck(button.dataset.confirm);
      return;
    }
    const actions = {
      [ID_PREFIX + "again"]: runAgain,
      [ID_PREFIX + "anyway"]: enterConfirming,
      [ID_PREFIX + "skip"]: skip,
      [ID_PREFIX + "done"]: done,
      [ID_PREFIX + "continue"]: proceed,
      [ID_PREFIX + "back"]: leaveConfirming,
    };
    if (actions[button.id]) actions[button.id]();
  });

  return { begin, skip, done, destroy };
}
