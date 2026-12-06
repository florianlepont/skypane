/*
 * SkyPane companion service -- promote-label.js.
 *
 * On the Release policy page the Promote button names the release the form will
 * promote. Without this file the button names the newest release while that one
 * is checked and reads "the selected version" once another is (a style rule
 * swaps the two). With it, the button names the exact release that is checked:
 * its wording comes from the button's data-promote-template, the page language's
 * "Promote #" with # standing for the version. The form is unchanged either
 * way: the checked radio is what the browser submits. No build step, ES5-safe
 * subset. The label goes in through textContent: no HTML-writing sink.
 */
(function () {
  "use strict";

  var buttons = document.querySelectorAll("button[data-promote-template]");
  var i;

  function name(button) {
    var form = button.form;
    var radio = form && form.querySelector('input[type="radio"][name="version"]:checked');
    if (radio) {
      button.textContent = button.getAttribute("data-promote-template").split("#").join(radio.value);
    }
  }

  for (i = 0; i < buttons.length; i += 1) {
    (function (button) {
      var refresh = function () { name(button); };
      button.form.addEventListener("change", refresh);
      window.addEventListener("pageshow", refresh);
      refresh();
    }(buttons[i]));
  }
}());
