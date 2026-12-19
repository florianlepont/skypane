/*
 * SkyPane companion service — profile-choice.js.
 *
 * The Profile row of a frame's Console page (companion/pages/
 * frame_profile_row.py) is a form of three radio tiles with a no-script
 * "Change" button. This file asks before a change: choosing another tile
 * puts the stored tile back at once (so the selected tile never moves
 * before the change is confirmed) and opens that profile's confirmation
 * dialog, whose own form carries the chosen profile and posts it. Cancel,
 * Escape and the close cross leave everything as it was. No build step,
 * ES5-safe subset. Served at companion/static_files.py's
 * PROFILE_CHOICE_SCRIPT_ROUTE.
 * No network call, no HTML-writing sink: it only sets the radios' checked
 * state and opens a dialog through modal.js. The server route checks the
 * role, the anti-forgery token and the value whatever this file does.
 */
(function () {
  "use strict";

  var FORM_CLASS = "profile-choice-form";
  var DIALOG_PREFIX = "profile-to-";

  function storedRadio(form) {
    var stored = form.getAttribute("data-stored") || "";
    var radios = form.querySelectorAll('input[type="radio"]');
    for (var i = 0; i < radios.length; i += 1) {
      if (radios[i].value === stored) {
        return radios[i];
      }
    }
    return null;
  }

  function onChange(evt) {
    var radio = evt.target;
    if (!radio || radio.type !== "radio") {
      return;
    }
    var form = radio.form;
    if (!form || !form.classList.contains(FORM_CLASS)) {
      return;
    }
    var stored = storedRadio(form);
    if (!stored || radio === stored || !window.SkyPaneModal) {
      return;
    }
    // The stored tile stays the checked one until the change is confirmed.
    stored.checked = true;
    var dialog = document.getElementById(
      DIALOG_PREFIX + radio.value + "-" + (form.getAttribute("data-frame") || ""));
    if (dialog) {
      window.SkyPaneModal.open(dialog, stored);
    }
  }

  document.addEventListener("change", onChange);
}());
