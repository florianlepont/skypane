/*
 * SkyPane companion service — wizard-place.js.
 *
 * The getting-started wizard's place pages (companion/pages/wizard_place_page.py):
 *  - "Where is the frame?": shows the address field and "My current
 *    position" (hidden without this script, which leaves the coordinates
 *    form instead). Typed addresses are looked up with OpenStreetMap's
 *    search service, in France only, at most one request in flight and one
 *    start per 1.1 s; each result row opens "How far?" with its coordinates.
 *  - "Which airport?": filters the listed airports as one types.
 *  - "How far?" and "Which runway?": the full-screen map, with the circle at
 *    true scale that follows the slider, or the airport's runways with the
 *    checked one drawn dark.
 * ES5-safe subset, no build step. Every string shown comes from the page's
 * own data-text-* attributes; no text from the search service is parsed as
 * markup.
 */
(function () {
  "use strict";

  var SEARCH_URL = "https://nominatim.openstreetmap.org/search";
  var TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
  var SEARCH_MIN_CHARS = 3;
  var SEARCH_DELAY_MS = 500;
  var SEARCH_LOCK_MS = 1100;
  var SEARCH_LIMIT = 5;
  var LABEL_MAX = 60;

  function fold(text) {
    var lower = String(text || "").toLowerCase();
    return lower.normalize ? lower.normalize("NFD").replace(/[̀-ͯ]/g, "") : lower;
  }

  function query(params) {
    return Object.keys(params).map(function (key) {
      return encodeURIComponent(key) + "=" + encodeURIComponent(params[key]);
    }).join("&");
  }

  function chevron() {
    var ns = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(ns, "svg");
    svg.setAttribute("width", "16");
    svg.setAttribute("height", "16");
    svg.setAttribute("viewBox", "0 0 16 16");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "2");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    var path = document.createElementNS(ns, "path");
    path.setAttribute("d", "M6 3.5 L10.5 8 L6 12.5");
    svg.appendChild(path);
    return svg;
  }

  // ---- Where is the frame? -------------------------------------------------

  function startNear(root) {
    var field = root.querySelector("[data-near-field]");
    var locate = root.querySelector("[data-near-locate]");
    var results = root.querySelector("[data-near-results]");
    var status = root.querySelector("[data-near-status]");
    var manual = root.querySelector("[data-near-manual]");
    var radiusHref = root.getAttribute("data-radius-href");
    var lang = root.getAttribute("data-lang") === "fr" ? "fr" : "en";
    var timer = null;
    var lastStart = 0;
    var busy = false;
    var wanted = "";

    function text(name) {
      return root.getAttribute("data-text-" + name) || "";
    }

    function say(message) {
      status.textContent = message;
    }

    function radiusUrl(lat, lon, label) {
      return radiusHref + "?" + query({
        lat: Number(lat).toFixed(6), lon: Number(lon).toFixed(6),
        label: String(label).slice(0, LABEL_MAX)
      });
    }

    function labelOf(item) {
      var display = typeof item.display_name === "string" ? item.display_name : "";
      var parts = display.split(",").map(function (part) { return part.trim(); });
      var first = parts.slice(0, 2).join(", ");
      return first || (typeof item.name === "string" ? item.name : "");
    }

    function show(list) {
      results.textContent = "";
      list.forEach(function (item) {
        var lat = parseFloat(item.lat);
        var lon = parseFloat(item.lon);
        if (!isFinite(lat) || !isFinite(lon)) {
          return;
        }
        var display = typeof item.display_name === "string" ? item.display_name : "";
        var label = labelOf(item);
        var row = document.createElement("a");
        row.className = "wizard-row";
        row.href = radiusUrl(lat, lon, label);
        var words = document.createElement("span");
        words.className = "wizard-row__words";
        var bold = document.createElement("b");
        bold.textContent = label;
        var rest = document.createElement("span");
        rest.textContent = display.split(",").slice(2, 4).join(",").trim();
        words.appendChild(bold);
        words.appendChild(rest);
        var go = document.createElement("span");
        go.className = "wizard-row__go";
        go.setAttribute("aria-hidden", "true");
        go.appendChild(chevron());
        row.appendChild(words);
        row.appendChild(go);
        results.appendChild(row);
      });
      say(results.children.length ? "" : text("none"));
    }

    function run() {
      timer = null;
      if (busy) {
        return;
      }
      var wait = lastStart + SEARCH_LOCK_MS - Date.now();
      if (wait > 0) {
        timer = window.setTimeout(run, wait);
        return;
      }
      var term = wanted;
      if (term.length < SEARCH_MIN_CHARS) {
        results.textContent = "";
        say("");
        return;
      }
      busy = true;
      lastStart = Date.now();
      say(text("searching"));
      var url = SEARCH_URL + "?" + query({
        format: "jsonv2", q: term, countrycodes: "fr", limit: String(SEARCH_LIMIT),
        "accept-language": lang
      });
      window.fetch(url, { credentials: "omit", referrerPolicy: "origin" })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("search failed");
          }
          return response.json();
        })
        .then(function (list) {
          busy = false;
          if (term === wanted) {
            show(Array.isArray(list) ? list : []);
          } else {
            run();
          }
        }, function () {
          busy = false;
          results.textContent = "";
          say(text("failed"));
        });
    }

    if (typeof window.fetch !== "function") {
      return;
    }
    manual.hidden = true;
    field.hidden = false;
    field.addEventListener("input", function () {
      wanted = field.value.trim().slice(0, 120);
      window.clearTimeout(timer);
      timer = window.setTimeout(run, SEARCH_DELAY_MS);
    });
    if (navigator.geolocation) {
      locate.hidden = false;
      locate.addEventListener("click", function () {
        say(text("searching"));
        navigator.geolocation.getCurrentPosition(function (position) {
          window.location.assign(radiusUrl(
            position.coords.latitude, position.coords.longitude, text("position")));
        }, function () {
          say(text("locate-failed"));
        }, { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 });
      });
    }
  }

  // ---- Which airport? ------------------------------------------------------

  function startAirport(root) {
    var field = root.querySelector("[data-airport-field]");
    var submit = root.querySelector("[data-airport-submit]");
    var rows = Array.prototype.slice.call(root.querySelectorAll("[data-search]"));
    var limit = parseInt(root.getAttribute("data-limit"), 10) || 12;
    var folded = rows.map(function (row) { return fold(row.getAttribute("data-search")); });
    submit.hidden = true;
    field.addEventListener("input", function () {
      var needle = fold(field.value.trim());
      var shown = 0;
      rows.forEach(function (row, index) {
        var match = needle && shown < limit && folded[index].indexOf(needle) !== -1;
        row.hidden = !match;
        if (match) {
          shown += 1;
        }
      });
    });
  }

  // ---- Maps ----------------------------------------------------------------

  function padding(sheet) {
    var header = document.querySelector(".wizard-progress");
    var top = header ? header.getBoundingClientRect().bottom + 16 : 120;
    var bottom = sheet ? sheet.getBoundingClientRect().height + 32 : 260;
    return { paddingTopLeft: [24, top], paddingBottomRight: [24, bottom] };
  }

  function startMap(el) {
    var L = window.L;
    if (!L) {
      return;
    }
    var lat = parseFloat(el.getAttribute("data-lat"));
    var lon = parseFloat(el.getAttribute("data-lon"));
    var sheet = document.querySelector(".wizard-sheet");
    var map = L.map(el, {
      zoomControl: false, attributionControl: false, zoomSnap: 0.25
    }).setView([lat, lon], 11);
    L.tileLayer(TILE_URL, { maxZoom: 18 }).addTo(map);
    document.documentElement.classList.add("wizard-map-ready");

    if (el.getAttribute("data-kind") === "radius") {
      var input = document.querySelector("[data-radius-input]");
      var readout = document.querySelector("[data-radius-readout]");
      var template = readout.getAttribute("data-template");
      var circle = L.circle([lat, lon], {
        radius: Number(input.value) * 1000, color: "#1F2430", weight: 2,
        opacity: 0.6, dashArray: "4 6", fillColor: "#1F2430", fillOpacity: 0.08
      }).addTo(map);
      L.circleMarker([lat, lon], {
        radius: 7, color: "#fff", weight: 3, fillColor: "#1F2430", fillOpacity: 1
      }).addTo(map);
      var fit = function () {
        map.fitBounds(circle.getBounds(), padding(sheet));
      };
      input.addEventListener("input", function () {
        circle.setRadius(Number(input.value) * 1000);
        readout.textContent = template.replace("%d", input.value);
        fit();
      });
      fit();
      return;
    }

    var runways = JSON.parse(el.getAttribute("data-runways") || "[]");
    var lines = {};
    var all = [];
    runways.forEach(function (runway) {
      lines[runway.id] = L.polyline(runway.ends, { lineCap: "butt" }).addTo(map);
      all = all.concat(runway.ends);
    });
    var restyle = function () {
      var checked = document.querySelector('input[name="runway"]:checked');
      Object.keys(lines).forEach(function (id) {
        var on = checked && checked.value === id;
        lines[id].setStyle(on ? { color: "#1F2430", weight: 9, opacity: 1 }
          : { color: "#8F99A8", weight: 6, opacity: 0.8 });
        if (on) {
          lines[id].bringToFront();
        }
      });
    };
    Array.prototype.forEach.call(
      document.querySelectorAll('input[name="runway"]'),
      function (radio) { radio.addEventListener("change", restyle); });
    restyle();
    if (all.length) {
      map.fitBounds(L.latLngBounds(all).pad(0.15), padding(sheet));
    }
  }

  var near = document.querySelector("[data-wizard-near]");
  if (near) {
    startNear(near);
  }
  var airport = document.querySelector("[data-wizard-airport]");
  if (airport) {
    startAirport(airport);
  }
  var mapEl = document.querySelector("[data-wizard-map]");
  if (mapEl) {
    startMap(mapEl);
  }
}());
