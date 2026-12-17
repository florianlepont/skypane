# SPDX-License-Identifier: AGPL-3.0-only
"""The contrast of an element's text in a real browser, from its computed colours: the text
colour composited over the stack of backgrounds behind it, white under them all."""


def _luminance(rgb):
    def channel(value):
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    red, green, blue = (channel(v) for v in rgb[:3])
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def ink_contrast(locator):
    """Contrast of an element's text from its computed colours: the text colour composited over
    the stack of backgrounds behind it, the page's own paint under them."""
    layers = locator.evaluate(
        """e => {
            const parse = c => {
                const n = (c.match(/[\\d.]+/g) || []).map(Number);
                // color-mix() resolves to color(srgb r g b / a) with channels in 0..1.
                return c.startsWith('color(') ? n.map((v, i) => (i < 3 ? v * 255 : v)) : n;
            };
            const out = [parse(getComputedStyle(e).color)];
            for (let n = e; n; n = n.parentElement) {
                const bg = parse(getComputedStyle(n).backgroundColor);
                if (bg.length === 3) bg.push(1);
                if (bg.length === 4 && bg[3] > 0) out.push(bg);
            }
            return out;
        }""")
    text, backgrounds = layers[0], layers[1:]
    surface = [255.0, 255.0, 255.0]
    for red, green, blue, alpha in reversed(backgrounds):
        surface = [alpha * c + (1 - alpha) * s for c, s in zip((red, green, blue), surface)]
    alpha = text[3] if len(text) == 4 else 1.0
    ink = [alpha * c + (1 - alpha) * s for c, s in zip(text[:3], surface)]
    light, dark = sorted((_luminance(ink), _luminance(surface)), reverse=True)
    return (light + 0.05) / (dark + 0.05)
