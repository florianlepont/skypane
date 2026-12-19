# SPDX-License-Identifier: AGPL-3.0-only
"""The frame identity label in a real Chromium: the page renders fully with
scripts blocked, and under print emulation only the label is left, at the
label's physical size, black on white, with everything inside its margin
(the printed address included) in English and in French.

The printed QR cannot be decoded here; its content is pinned by the HTTP tests
and one person scans a printed label at the bench."""
import re

import pytest

import fleet_console_support as fx
from companion import auth, oidc
from server import fleet_db, fleet_ops, hardware

pytestmark = pytest.mark.browser

LIVE = hardware.LEGACY_KEY
MAC = "02:00:00:00:00:01"
ORIGIN = "https://frames.example.test"
# The longest host the label is built to hold on its one address line.
LONG_HOST = "frames-for-the-family.example.test"
CSS_PX_PER_MM = 96 / 25.4
PT_PER_MM = 72 / 25.4
LABEL_MM = (62, 29)
MARGIN_MM = 2
QR_MM = 19
MIN_MODULE_MM = 0.4
TOLERANCE_PX = 1.0

_LABEL_JS = """() => {
  const label = document.querySelector(".prepare-label");
  const box = label.getBoundingClientRect();
  const style = getComputedStyle(label);
  const inner = {
    left: box.left + parseFloat(style.paddingLeft),
    top: box.top + parseFloat(style.paddingTop),
    right: box.right - parseFloat(style.paddingRight),
    bottom: box.bottom - parseFloat(style.paddingBottom),
  };
  const textRect = (el) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    return range.getBoundingClientRect();
  };
  const parts = [];
  for (const el of label.querySelectorAll(":scope > *, .prepare-label__text > *")) {
    const rect = el.matches(".prepare-label__qr") ? el.getBoundingClientRect() : textRect(el);
    parts.push({
      name: el.className,
      left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom,
      clipped: el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1,
      text: el.textContent.trim(),
    });
  }
  const svg = label.querySelector("svg").getBoundingClientRect();
  const view = label.querySelector("svg").viewBox.baseVal;
  return {
    box: {left: box.left, top: box.top, width: box.width, height: box.height},
    inner, parts,
    overflow: label.scrollWidth > label.clientWidth + 1 || label.scrollHeight > label.clientHeight + 1,
    qr: {width: svg.width, height: svg.height, modules: view.width},
    color: style.color, background: style.backgroundColor,
    width_var: style.getPropertyValue("--label-width").trim(),
    height_var: style.getPropertyValue("--label-height").trim(),
    margin_var: style.getPropertyValue("--label-margin").trim(),
    text_colors: Array.from(label.querySelectorAll("p")).map((p) => getComputedStyle(p).color),
  };
}"""

_CHROME_JS = """() => {
  const hidden = (selector) => {
    const els = Array.from(document.querySelectorAll(selector));
    return els.map((el) => el.getBoundingClientRect().width * el.getBoundingClientRect().height
      > 0 && getComputedStyle(el).visibility !== "hidden");
  };
  return {
    sidebar: hidden(".dashboard-sidebar"), header: hidden(".site-header"),
    tabBar: hidden(".tab-bar"), pageHeader: hidden("main h1, main .page-header"),
    hint: hidden(".prepare-label-hint"), toast: hidden(".toast-region"),
    bodyHeight: document.body.getBoundingClientRect().height,
    htmlBackground: getComputedStyle(document.documentElement).backgroundColor,
    bodyBackground: getComputedStyle(document.body).backgroundColor,
    htmlImage: getComputedStyle(document.documentElement).backgroundImage,
  };
}"""


@pytest.fixture
def rig(app_server_in_process):
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    server.apply_env({oidc.ENV_PUBLIC_URL: ORIGIN})
    conn = fleet_db.connect(server.state_dir)
    try:
        label_id = fleet_ops.prepare_commit(
            conn, server.state_dir, MAC, LIVE, "fw-v1.2.2", "ab" * 32, fx.ACTOR,
            profile="plane").label_id
    finally:
        conn.close()
    return server, label_id


def _open(new_context, server, label_id, lang="en", scripts=True, viewport=None):
    extra = {} if viewport is None else {"viewport": viewport}
    context = new_context(java_script_enabled=scripts, **extra)
    name, value = fx.admin_cookie(server.state_dir).split("=", 1)
    context.add_cookies([
        {"name": name, "value": value, "url": server.base_url(),
         "httpOnly": True, "sameSite": "Strict"},
        {"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()},
    ])
    page = context.new_page()
    page.goto(server.url("/fleet/prepare/label/" + label_id))
    return page


def test_works_without_scripts(new_context, rig):
    server, label_id = rig
    page = _open(new_context, server, label_id, scripts=False)

    label = page.locator(".prepare-label")
    assert label.is_visible()
    assert page.locator(".prepare-label svg").is_visible()
    assert label_id in label.inner_text()
    assert hardware.get_profile(LIVE).label in label.inner_text()
    assert "frames.example.test/frame-data" in label.inner_text()
    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")


def test_the_label_fits_a_phone_screen_without_scrolling_sideways(new_context, rig):
    server, label_id = rig
    page = _open(new_context, server, label_id, viewport={"width": 360, "height": 740})
    assert page.locator(".prepare-label").is_visible()
    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")


_LAST_LINE_WORDS = """() => {
  const e = document.querySelector('.prepare-label__type');
  const range = document.createRange(), node = e.firstChild, words = [];
  let at = 0;
  for (const word of node.textContent.split(' ')) {
    range.setStart(node, at); range.setEnd(node, at + word.length);
    words.push({word, top: Math.round(range.getBoundingClientRect().top)});
    at += word.length + 1;
  }
  const last = Math.max(...words.map(w => w.top));
  return {lines: new Set(words.map(w => w.top)).size,
          last: words.filter(w => w.top === last).map(w => w.word)};
}"""


def test_the_hardware_name_never_leaves_one_word_alone_on_its_last_line(new_context, rig):
    server, label_id = rig
    page = _open(new_context, server, label_id, viewport={"width": 1440, "height": 900})
    found = page.evaluate(_LAST_LINE_WORDS)
    if found["lines"] > 1:
        assert len(found["last"]) > 1, found


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_label_is_black_on_white_on_screen_in_every_theme(new_context, rig, theme):
    server, label_id = rig
    page = _open(new_context, server, label_id)
    page.evaluate("(t) => document.documentElement.setAttribute('data-ui-theme', t)", theme)
    info = page.evaluate(_LABEL_JS)
    assert info["background"] == "rgb(255, 255, 255)"
    assert set(info["text_colors"]) == {"rgb(0, 0, 0)"}


def _mm(px):
    return px / CSS_PX_PER_MM


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_print_layout_shows_only_the_label_at_label_size_black_on_white(
        new_context, rig, lang):
    server, label_id = rig
    page = _open(new_context, server, label_id, lang=lang)
    page.emulate_media(media="print")

    chrome = page.evaluate(_CHROME_JS)
    for name in ("sidebar", "header", "tabBar", "pageHeader", "hint", "toast"):
        assert not any(chrome[name]), name
    assert chrome["htmlBackground"] == "rgb(255, 255, 255)"
    assert chrome["bodyBackground"] in ("rgb(255, 255, 255)", "rgba(0, 0, 0, 0)")
    assert chrome["htmlImage"] == "none"

    info = page.evaluate(_LABEL_JS)
    assert abs(info["box"]["width"] - LABEL_MM[0] * CSS_PX_PER_MM) <= TOLERANCE_PX
    assert abs(info["box"]["height"] - LABEL_MM[1] * CSS_PX_PER_MM) <= TOLERANCE_PX
    assert (info["width_var"], info["height_var"], info["margin_var"]) == (
        "%dmm" % LABEL_MM[0], "%dmm" % LABEL_MM[1], "%dmm" % MARGIN_MM)
    assert abs(info["box"]["left"]) <= TOLERANCE_PX and abs(info["box"]["top"]) <= TOLERANCE_PX
    assert info["background"] == "rgb(255, 255, 255)"
    assert set(info["text_colors"]) == {"rgb(0, 0, 0)"}
    assert chrome["bodyHeight"] <= LABEL_MM[1] * CSS_PX_PER_MM + TOLERANCE_PX


def test_print_layout_qr_has_a_fixed_physical_size_a_scanner_can_read(new_context, rig):
    server, label_id = rig
    page = _open(new_context, server, label_id)
    page.emulate_media(media="print")
    qr = page.evaluate(_LABEL_JS)["qr"]

    assert abs(_mm(qr["width"]) - QR_MM) <= TOLERANCE_PX / CSS_PX_PER_MM
    assert abs(qr["width"] - qr["height"]) <= TOLERANCE_PX
    assert _mm(qr["width"]) / qr["modules"] >= MIN_MODULE_MM


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("host", ["frames.example.test", LONG_HOST])
@pytest.mark.parametrize("type_key", sorted(
    key for key, profile in hardware.REGISTRY.items() if not profile.simulated))
def test_print_layout_every_line_fits_inside_the_margin(
        new_context, rig, lang, host, type_key):
    server, _label_id = rig
    server.apply_env({oidc.ENV_PUBLIC_URL: "https://" + host})
    mac = "02:00:00:00:00:%02x" % (10 + sorted(hardware.REGISTRY).index(type_key))
    conn = fleet_db.connect(server.state_dir)
    try:
        label_id = fleet_ops.prepare_commit(
            conn, server.state_dir, mac, type_key, "fw-v1.2.2", "cd" * 32, fx.ACTOR,
            environ={hardware.SECOND_ENV_VAR: "1"}, profile="plane").label_id
    finally:
        conn.close()
    page = _open(new_context, server, label_id, lang=lang)
    page.emulate_media(media="print")
    info = page.evaluate(_LABEL_JS)

    assert not info["overflow"]
    names = {part["name"] for part in info["parts"]}
    assert {"prepare-label__qr", "prepare-label__brand", "prepare-label__type",
            "prepare-label__scan", "prepare-label__address", "prepare-label__id mono"} <= names
    inner = info["inner"]
    for part in info["parts"]:
        assert not part["clipped"], part["name"]
        assert part["left"] >= inner["left"] - 0.5, part["name"]
        assert part["top"] >= inner["top"] - 0.5, part["name"]
        assert part["right"] <= inner["right"] + 0.5, part["name"]
        assert part["bottom"] <= inner["bottom"] + 0.5, part["name"]
    address = next(p for p in info["parts"] if p["name"] == "prepare-label__address")
    assert address["text"] == host + "/frame-data"


def test_print_layout_prints_one_page_of_label_size(new_context, rig):
    server, label_id = rig
    page = _open(new_context, server, label_id)
    pdf = page.pdf(prefer_css_page_size=True, print_background=True)

    pages = re.findall(rb"/Type\s*/Page\b(?!s)", pdf)
    assert len(pages) == 1
    box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]", pdf)
    assert box is not None
    assert abs(float(box.group(1)) - LABEL_MM[0] * PT_PER_MM) <= 1.0
    assert abs(float(box.group(2)) - LABEL_MM[1] * PT_PER_MM) <= 1.0


_CUT_FRAME_JS = """() => {
  const label = document.querySelector(".prepare-label");
  const style = getComputedStyle(label);
  const mac = label.querySelector(".prepare-label__mac");
  const text = label.querySelector(".prepare-label__text").getBoundingClientRect();
  const macBox = mac.getBoundingClientRect();
  return {style: style.borderTopStyle, color: style.borderTopColor,
          width: parseFloat(style.borderTopWidth), mac: mac.textContent.trim(),
          macInsideText: macBox.bottom <= text.bottom + 1 && macBox.right <= text.right + 1};
}"""


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_print_layout_has_a_dashed_cut_frame_and_the_mac_address(new_context, rig, lang):
    server, label_id = rig
    page = _open(new_context, server, label_id, lang=lang)
    page.emulate_media(media="print")
    found = page.evaluate(_CUT_FRAME_JS)
    assert found["style"] == "dashed" and found["color"] == "rgb(0, 0, 0)", found
    assert 0.15 * CSS_PX_PER_MM <= found["width"] <= 0.4 * CSS_PX_PER_MM, found
    assert found["mac"] == MAC.upper() and found["macInsideText"], found
