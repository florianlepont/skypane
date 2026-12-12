/*
 * SkyPane companion service — airline-types.js.
 *
 * The airline editor lists each airline closed; its aircraft-type rows are
 * fetched from the address on the airline's <tbody> (data-types-src) when its
 * chevron first opens, so the page does not carry, build and style hundreds
 * of rows nobody has opened. Without a script the page links to a view that
 * holds every row (see airline_table.py). ES5-safe subset.
 */
(function () {
  "use strict";

  var SRC_ATTR = "data-types-src";
  var LOADING_ATTR = "data-types-loading";

  function insert(group, html) {
    var template = document.createElement("template");
    template.innerHTML = html;
    group.appendChild(template.content);
    group.removeAttribute(SRC_ATTR);
  }

  function fill(group) {
    var src = group.getAttribute(SRC_ATTR);
    if (!src || group.hasAttribute(LOADING_ATTR) || !window.fetch) {
      return;
    }
    group.setAttribute(LOADING_ATTR, "");
    window.fetch(src, { credentials: "same-origin" }).then(function (response) {
      return response.ok ? response.text() : "";
    }).then(function (html) {
      if (html) {
        insert(group, html);
      }
      group.removeAttribute(LOADING_ATTR);
    }, function () {
      // A failed request leaves the group closed-looking; the next toggle retries.
      group.removeAttribute(LOADING_ATTR);
    });
  }

  function groupOf(details) {
    var node = details;
    while (node && node.tagName !== "TBODY") {
      node = node.parentNode;
    }
    return node;
  }

  // A toggle does not bubble, so it is caught on the way down.
  document.addEventListener("toggle", function (evt) {
    var details = evt.target;
    if (details && details.classList && details.classList.contains("airlines-expand")
        && details.open) {
      var group = groupOf(details);
      if (group) {
        fill(group);
      }
    }
  }, true);

  // The Console's "Expand all": opens every airline in view (the filter hides the others), or,
  // when they all are open, folds them back; the button names what its next press does.
  function inView() {
    var found = [];
    var groups = document.querySelectorAll("tbody.airline-group:not([hidden])");
    for (var g = 0; g < groups.length; g++) {
      var details = groups[g].querySelector("details.airlines-expand");
      if (details) {
        found.push(details);
      }
    }
    return found;
  }

  function syncExpandAll() {
    var button = document.querySelector("[data-expand-all]");
    if (!button) {
      return;
    }
    var all = inView();
    var every = all.length > 0;
    for (var d = 0; d < all.length; d++) {
      every = every && all[d].open;
    }
    button.textContent = button.getAttribute(every ? "data-label-collapse" : "data-label-expand");
  }

  document.addEventListener("click", function (evt) {
    var button = evt.target && evt.target.closest ? evt.target.closest("[data-expand-all]") : null;
    if (!button) {
      return;
    }
    var all = inView();
    var open = false;
    for (var a = 0; a < all.length; a++) {
      open = open || !all[a].open;
    }
    for (var b = 0; b < all.length; b++) {
      all[b].open = open;
    }
    syncExpandAll();
  });
  document.addEventListener("toggle", syncExpandAll, true);

  // In a card the designators are a two-line secondary line under the name; a
  // tap on the name shows them all, a second tap folds them back.
  document.addEventListener("click", function (evt) {
    var name = evt.target && evt.target.closest ? evt.target.closest(".airlines-type") : null;
    var label = name && name.parentNode;
    if (label && label.classList.contains("airlines-type-label")) {
      label.classList.toggle("is-expanded");
    }
  });

  var opened = document.querySelectorAll("details.airlines-expand[open]");
  for (var i = 0; i < opened.length; i++) {
    var group = groupOf(opened[i]);
    if (group) {
      fill(group);
    }
  }
}());
