/*
 * SkyPane companion service -- promote-label.js.
 *
 * On the Release policy page the Version row opens the native list of the releases that can
 * be promoted. Without this file the row keeps showing the newest release and the Promote
 * button names it while that one is selected, reading "the selected version" once another is
 * (a style rule swaps the two). With it, the row shows the selected release (its Newest mark
 * only when that is the newest) and the button names it: its wording comes from the button's
 * data-promote-template, the page language's "Promote #" with # standing for the version. The
 * form is unchanged either way: the selected option is what the browser submits. No build
 * step, ES5-safe subset. Text goes in through textContent: no HTML-writing sink.
 */
(function () {
  "use strict";

  var buttons = document.querySelectorAll("button[data-promote-template]");
  var i;

  function name(button) {
    var form = button.form;
    var list = form && form.querySelector('select[name="version"]');
    var shown = form && form.querySelector("[data-promote-version]");
    var newest = form && form.querySelector("[data-promote-newest]");
    if (!list || list.selectedIndex < 0) {
      return;
    }
    button.textContent = button.getAttribute("data-promote-template").split("#").join(list.value);
    if (shown) {
      shown.textContent = list.value;
    }
    if (newest) {
      newest.hidden = list.selectedIndex !== 0;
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
