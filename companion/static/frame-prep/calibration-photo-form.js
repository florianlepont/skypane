/*
 * SkyPane companion - frame-prep/calibration-photo-form.js.
 *
 * The photo input of the four hidden-pixel counts: the administrator chooses a
 * JPEG or PNG photo of the frame showing the calibration screen, the browser
 * decodes it, calibration-photo.js reads it, and the four fields receive the
 * proposed counts, still editable and never saved from here.
 *
 * The photo stays in the browser. It is decoded with createImageBitmap (not
 * loaded from an address, so the page policy's image sources do not apply),
 * its pixels are read on a canvas, and the bitmap, the canvas and the pixels
 * are released once the reading is done; the file input is emptied so no form
 * can carry it. The module makes no request, writes nothing to storage, and
 * shows no picture of the photo.
 *
 * The module holds no sentence of its own: the block carries each message in
 * the page's language as a data attribute (data-msg-proposed, -check-side,
 * -marks, -tilted, -unreadable, -format, -failed). The block is hidden until
 * this module attaches to it, so without script only the typed fields exist.
 *
 * The block holds: [data-photo-input] (the file input, no name),
 * [data-photo-choose] (the button that opens it) and [data-photo-status] (the
 * line that says what happened). Its data-calibration-photo attribute is the id
 * of the dialog or step whose fields it fills: the fields are the elements
 * with the ids <that id>-left, -top, -right and -bottom.
 */
import {CONFIDENCE_THRESHOLD, readCalibration} from "/static/frame-prep/calibration-photo.js";

const SIDES = ["left", "top", "right", "bottom"];
const ACCEPTED_TYPES = ["image/jpeg", "image/png"];
const ACCEPTED_NAMES = /\.(jpe?g|png)$/i;
// The longest side of the pixels handed to the reader: a larger photo is reduced on
// the canvas, so a 48 megapixel photo does not need 200 MB of pixels.
const MAX_DECODED_SIDE = 4096;
const MESSAGE_BY_REASON = {
  marks_not_found: "marks",
  residual_too_large: "tilted",
  margin_over_limit: "marks",
  too_tilted: "tilted",
  unreadable_side: "unreadable",
};
const CHECK_SUFFIX = "-photo-check";

function message(block, name) {
  return block.getAttribute("data-msg-" + name) || "";
}

function acceptedFile(file) {
  if (ACCEPTED_TYPES.includes(file.type)) return true;
  return file.type === "" && ACCEPTED_NAMES.test(file.name || "");
}

// Reads the pixels of a decoded bitmap, reduced to MAX_DECODED_SIDE on its long side.
function pixelsOf(bitmap) {
  const factor = Math.min(1, MAX_DECODED_SIDE / Math.max(bitmap.width, bitmap.height));
  const width = Math.max(1, Math.round(bitmap.width * factor));
  const height = Math.max(1, Math.round(bitmap.height * factor));
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  try {
    const context = canvas.getContext("2d", {willReadFrequently: true});
    context.drawImage(bitmap, 0, 0, width, height);
    return context.getImageData(0, 0, width, height);
  } finally {
    canvas.width = 0;
    canvas.height = 0;
  }
}

// A photo as upright RGBA pixels: createImageBitmap turns it by its orientation tag.
async function decode(file) {
  const bitmap = await createImageBitmap(file, {imageOrientation: "from-image"});
  try {
    return pixelsOf(bitmap);
  } finally {
    bitmap.close();
  }
}

function clearChecks(fields) {
  for (const side of SIDES) {
    const field = fields[side];
    field.removeAttribute("data-autofilled");
    const note = document.getElementById(field.id + CHECK_SUFFIX);
    if (note) {
      const rest = (field.getAttribute("aria-describedby") || "")
        .split(/\s+/).filter((id) => id && id !== note.id);
      if (rest.length) field.setAttribute("aria-describedby", rest.join(" "));
      else field.removeAttribute("aria-describedby");
      note.remove();
    }
  }
}

function markToCheck(block, field) {
  const note = document.createElement("p");
  note.className = "text-label";
  note.id = field.id + CHECK_SUFFIX;
  note.textContent = message(block, "check-side");
  field.insertAdjacentElement("afterend", note);
  const described = (field.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean);
  described.push(note.id);
  field.setAttribute("aria-describedby", described.join(" "));
}

// True when every side the reading holds is a whole count the field accepts; a side the
// reading could not read (null) is left for the administrator to type in.
function usable(fields, reading) {
  return SIDES.every((side) => {
    const count = reading.margins && reading.margins[side];
    if (count === null) return true;
    const field = fields[side];
    const low = field.min === "" ? 0 : Number(field.min);
    const high = field.max === "" ? Infinity : Number(field.max);
    return Number.isInteger(count) && count >= low && count <= high;
  });
}

// Fills the sides the photo gave and empties the ones it could not read, each marked to check.
// Returns true when every side was read.
function fill(block, fields, reading) {
  clearChecks(fields);
  let complete = true;
  for (const side of SIDES) {
    const field = fields[side];
    const unread = reading.margins[side] === null;
    field.value = unread ? "" : String(reading.margins[side]);
    field.dispatchEvent(new Event("input", {bubbles: true}));
    field.dispatchEvent(new Event("change", {bubbles: true}));
    if (unread) {
      complete = false;
      markToCheck(block, field);
      continue;
    }
    // Tinted until the administrator types in it: the number came from the photo.
    field.setAttribute("data-autofilled", "");
    field.addEventListener("input", (event) => {
      if (event.isTrusted) field.removeAttribute("data-autofilled");
    }, {once: false});
    // Anything that is not a confident number (a missing or not-a-number confidence
    // included) is shown as one to check.
    if (!(reading.confidence[side] >= CONFIDENCE_THRESHOLD)) markToCheck(block, field);
  }
  return complete;
}

// The result panel: a bold title and one short sentence, so a reading or a refusal is seen
// at once; the numbers themselves are in the tinted fields.
function sayInStatus(status, text, block, tone) {
  status.textContent = "";
  status.hidden = text === "";
  status.removeAttribute("data-tone");
  if (text === "") return;
  status.setAttribute("data-tone", tone || "info");
  if (tone) {
    const title = document.createElement("strong");
    title.className = "photo-result__title";
    title.textContent = message(block, tone === "ok" ? "title-read" : "title-refused");
    status.append(title);
  }
  const sentence = document.createElement("span");
  sentence.textContent = text;
  status.append(sentence);
  // A result below the fold of a short dialog scrolls into view.
  if (typeof status.scrollIntoView === "function") status.scrollIntoView({block: "nearest"});
}

async function handle(block, fields, file, status, isCurrent) {
  if (!acceptedFile(file)) {
    sayInStatus(status, message(block, "format"), block, "warn");
    return;
  }
  try {
    const pixels = await decode(file);
    // Let the page paint before the reading, which takes a fraction of a second.
    await new Promise((resolve) => setTimeout(resolve, 0));
    if (!isCurrent()) return;
    const reading = readCalibration(pixels);
    if (reading.ok && !usable(fields, reading)) {
      sayInStatus(status, message(block, "unreadable"), block, "warn");
    } else if (reading.ok) {
      const complete = fill(block, fields, reading);
      sayInStatus(status, message(block, complete ? "proposed" : "partial"), block, "ok");
    } else {
      sayInStatus(
        status, message(block, MESSAGE_BY_REASON[reading.reason] || "failed"), block, "warn");
    }
  } catch (error) {
    if (isCurrent()) sayInStatus(status, message(block, "failed"), block, "warn");
  }
}

/**
 * Shows the photo block and wires its file input to the four fields.
 * `fields` maps "left", "top", "right" and "bottom" to the number inputs.
 * Returns a function that undoes it (the block hidden again, the listeners gone, a reading
 * still under way dropped, the status and the per-side notes cleared), or null when the
 * block or the fields are not all there.
 */
export function attachPhotoReader(block, fields) {
  const input = block.querySelector("[data-photo-input]");
  const choose = block.querySelector("[data-photo-choose]");
  const status = block.querySelector("[data-photo-status]");
  if (!input || !status || SIDES.some((side) => !fields[side])) return null;
  let latest = 0;
  const open = () => input.click();
  // One reading, however the photo arrived: the file chooser or a drop on the block.
  const read = (file) => {
    latest += 1;
    const mine = latest;
    sayInStatus(status, "", block);
    clearChecks(fields);
    block.setAttribute("aria-busy", "true");
    handle(block, fields, file, status, () => mine === latest).finally(() => {
      if (mine === latest) block.removeAttribute("aria-busy");
    });
  };
  const onChange = () => {
    const file = input.files && input.files[0];
    input.value = "";
    if (file) read(file);
  };
  const carriesFiles = (event) => {
    const types = event.dataTransfer && event.dataTransfer.types;
    return !!types && Array.from(types).includes("Files");
  };
  // Dropping a photo on the block reads it; the highlight shows the block takes it.
  let entered = 0;
  const onDragEnter = (event) => {
    if (!carriesFiles(event)) return;
    event.preventDefault();
    entered += 1;
    block.setAttribute("data-dragging", "");
  };
  const onDragOver = (event) => {
    if (!carriesFiles(event)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
  };
  const onDragLeave = () => {
    entered = Math.max(0, entered - 1);
    if (entered === 0) block.removeAttribute("data-dragging");
  };
  const onDrop = (event) => {
    if (!carriesFiles(event)) return;
    event.preventDefault();
    entered = 0;
    block.removeAttribute("data-dragging");
    const file = event.dataTransfer.files && event.dataTransfer.files[0];
    if (file) read(file);
  };
  if (choose) choose.addEventListener("click", open);
  input.addEventListener("change", onChange);
  block.addEventListener("dragenter", onDragEnter);
  block.addEventListener("dragover", onDragOver);
  block.addEventListener("dragleave", onDragLeave);
  block.addEventListener("drop", onDrop);
  block.hidden = false;
  return () => {
    latest += 1;
    if (choose) choose.removeEventListener("click", open);
    input.removeEventListener("change", onChange);
    block.removeEventListener("dragenter", onDragEnter);
    block.removeEventListener("dragover", onDragOver);
    block.removeEventListener("dragleave", onDragLeave);
    block.removeEventListener("drop", onDrop);
    block.removeAttribute("data-dragging");
    input.value = "";
    block.removeAttribute("aria-busy");
    clearChecks(fields);
    sayInStatus(status, "", block);
    block.hidden = true;
  };
}

/** Attaches every photo block under `root` to the fields its attribute names. */
export function attachAll(root) {
  for (const block of root.querySelectorAll("[data-calibration-photo]")) {
    const prefix = block.getAttribute("data-calibration-photo");
    const fields = {};
    for (const side of SIDES) fields[side] = document.getElementById(prefix + "-" + side);
    attachPhotoReader(block, fields);
  }
}
