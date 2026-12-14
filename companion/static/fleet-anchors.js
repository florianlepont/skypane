/*
 * SkyPane companion service — fleet-anchors.js.
 *
 * A frame's page is its sections stacked. When the server named a section to bring
 * into view (a save or a dialog returning to Settings or Access), this file scrolls
 * a phone to it once the page has loaded. On a wide screen the list of frames
 * scrolls inside its own panel, so the selected frame's row is brought to the
 * middle of that panel when the page opens. No build step, ES5-safe subset. Served
 * by companion/static_files.py's FLEET_ANCHORS_SCRIPT_ROUTE. No HTML-writing sink.
 */
(function () {
  "use strict";

  var FOCUS_ATTR = "data-fleet-focus";
  var SECTION_PREFIX = "fleet-section-";

  // The list panel scrolls by itself; centre the selected row in it without
  // moving the page. Nothing happens when the panel is not shown (a phone
  // shows the list on its own page) or the row is already fully visible.
  function showSelectedRow() {
    var row = document.querySelector(".fleet-list__body .fleet-frame-row.is-selected");
    var panel = row ? row.parentNode : null;
    while (panel && panel.className.indexOf("fleet-list__body") === -1) {
      panel = panel.parentNode;
    }
    if (!panel || !panel.getClientRects().length) {
      return;
    }
    var box = row.getBoundingClientRect();
    var view = panel.getBoundingClientRect();
    if (box.top < view.top || box.bottom > view.bottom) {
      panel.scrollTop += (box.top - view.top) - (view.height - box.height) / 2;
    }
  }
  showSelectedRow();

  // A section the server named is brought to the top of a phone's screen; nothing moves on a
  // wide screen where the whole column is on screen.
  function bringNamedSectionToTop() {
    var holder = document.querySelector("[" + FOCUS_ATTR + "]");
    var wanted = holder ? document.getElementById(SECTION_PREFIX + holder.getAttribute(FOCUS_ATTR)) : null;
    if (wanted && !window.location.hash && window.matchMedia("(max-width: 959.98px)").matches) {
      // A little above the section, so the rise of the page's opening never cuts its heading.
      window.scrollTo(0, Math.max(0, wanted.getBoundingClientRect().top + window.pageYOffset - 24));
    }
  }

  bringNamedSectionToTop();
})();
