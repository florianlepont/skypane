/*
 * SkyPane companion service — nav-dropdown.js.
 *
 * Shell script present on every page. It marks the document as script-capable
 * (the "js" class the stylesheet's .js-scoped rules wait for), and on a Console
 * page adds the compact title bar a phone shows once the title has scrolled
 * away and opens the view a phone's "Show" list chooses. No build step, ES5-safe subset. Served by companion/app.py's
 * NAV_SCRIPT_ROUTE. Never a network call, a timer or persistent state.
 */
(function () {
  "use strict";

  // Runs unconditionally: style.css's .js-scoped rules must never be left
  // unresolved, whatever the page holds.
  document.documentElement.className += " js";

  // A Console phone's "Show <choice> ›" row over links: its native list opens the chosen view.
  var picks = document.querySelectorAll("select[data-filter-pick-link]");
  for (var pi = 0; pi < picks.length; pi++) {
    picks[pi].addEventListener("change", function (evt) {
      window.location.assign(evt.target.value);
    });
  }

  // A "Frame / All frames ›" row inside a GET form: a choice submits the form, so its
  // submit button is only needed without a script.
  var submits = document.querySelectorAll("select[data-pick-submit]");
  for (var si = 0; si < submits.length; si++) {
    submits[si].addEventListener("change", function (evt) {
      if (evt.target.form) {
        evt.target.form.submit();
      }
    });
  }

  // The Console on a phone: once the page's title has scrolled away, a compact bar at the top
  // of the screen repeats it (with a frame's state dot) beside the way back. It copies what the
  // page already holds, so it stays out of the accessibility tree and the tab order; the
  // stylesheet draws it below 960px only. Text is copied with textContent, never as markup.
  var shell = document.querySelector(".dashboard-shell--console");
  var title = shell && shell.querySelector("main h1");
  if (!title || !("IntersectionObserver" in window)) {
    return;
  }
  var bar = document.createElement("div");
  bar.className = "console-compact-head";
  bar.setAttribute("aria-hidden", "true");
  // Hidden everywhere but where the phone sheet draws it.
  bar.setAttribute("hidden", "");
  var start = document.createElement("span");
  var back = shell.querySelector("main a.fleet-back, main a.console-back");
  if (back) {
    var link = document.createElement("a");
    link.className = "console-compact-head__back";
    link.setAttribute("href", back.getAttribute("href"));
    link.setAttribute("tabindex", "-1");
    var label = document.createElement("span");
    label.textContent = back.getAttribute("data-compact-label") || back.textContent.trim();
    link.appendChild(label);
    start.appendChild(link);
  }
  var name = document.createElement("span");
  name.className = "console-compact-head__title";
  var dot = shell.querySelector(".fleet-head__state .dot");
  if (dot) {
    var copy = document.createElement("span");
    copy.className = dot.className;
    name.appendChild(copy);
  }
  var words = document.createElement("span");
  words.className = "console-compact-head__name";
  words.textContent = title.textContent.trim();
  name.appendChild(words);
  bar.appendChild(start);
  bar.appendChild(name);
  bar.appendChild(document.createElement("span"));
  shell.appendChild(bar);
  new window.IntersectionObserver(function (entries) {
    var entry = entries[entries.length - 1];
    var gone = !entry.isIntersecting && entry.boundingClientRect.top < 0;
    if (gone) {
      bar.classList.add("is-shown");
    } else {
      bar.classList.remove("is-shown");
    }
  }).observe(title);
})();
