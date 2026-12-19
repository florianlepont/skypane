# Photo palette and look per panel type

How the six inks were measured, and the photo look the owner approved on
the glass for each real panel type. `server/photo/palette.py`
(`MEASURED_RGB_BY_TYPE`, `PHOTO_RGB_BY_TYPE`) and `server/photo/tone.py`
(`natural_params`) hold these values; the plane palette
(`server/panel_format.py`) is not affected.

## Ink measurement

Method, 2026-12-19: each frame showed a chart of the six inks as large
patches with a black and white checkerboard; the owner photographed the
chart with his phone in daylight and sent the photos. Each patch was read
as the average of its central half, white normalised to 255, and the
checkerboard compared with the mean of the black and white patches as a
check of the phone's tone curve. The first photos had reflections and were
retaken: the 13.3-inch at an angle (no glare, but washed out), the 7.3-inch
at a steep angle.

| Ink | 13.3-inch measured | 7.3-inch measured | Nominal (plane) |
|-----|--------------------|-------------------|-----------------|
| Black | 121, 118, 125 | 62, 46, 52 | 0, 0, 0 |
| White | 255, 255, 255 | 255, 255, 255 | 255, 255, 255 |
| Yellow | 255, 247, 146 | 255, 234, 59 | 240, 224, 80 |
| Red | 187, 116, 120 | 177, 49, 51 | 160, 32, 32 |
| Blue | 129, 153, 205 | 65, 88, 142 | 45, 95, 155 |
| Green | 145, 160, 154 | 68, 106, 101 | 50, 105, 65 |

The checkerboard read about 0.23 darker than expected on both photos (phone
tone curve and flare), so black reads too light in both. The 13.3-inch
values are kept as a record but not used.

The mat of the 13.3-inch frame hides about 20 pixels on each side (a little
more on the right); the photo still fills the whole panel there, as that
type has no per-frame window. The 7.3-inch window (left 48, top 30, right
50, bottom 0 on the owner's frame) was confirmed on the chart.

## Approved look

Chosen by the owner on both frames on 2026-12-19, first on contact sheets
of variants, then on each of eight of his own photos full frame (faces,
backlit selfie, night scenes, dark indoor, snow, grass). Confirmed by the
owner on 2026-12-19 ("Oui, fige et remets les avions").

| Setting | 7.3-inch (EE04) | 13.3-inch (EE02) |
|---------|-----------------|------------------|
| Palette | nominal inks | half way between nominal and the 7.3-inch measurement: 31,23,26 / 255,255,255 / 248,229,70 / 168,40,42 / 55,92,148 / 59,106,83 |
| Gamma | 1.0 | adapted to the photo: 0.75 at or below mean luminance 60, 1.0 at or above 110, linear in between |
| S-curve | 0 | 0.15 |
| Saturation | 1.0 | 0.80 |
| Skin saturation | 1.0 | 1.05 |
| Sharpen | no | yes |
| Kernel | Floyd-Steinberg | Floyd-Steinberg |

Why the 13.3-inch differs: with the nominal look its night photos lost
their shadows, a fixed lighter gamma washed out daylight photos, and full
saturation turned a blue object into a flat block. The adapted gamma gave
both night and daylight photos the setting the owner picked for each.

Render time: about 0.26 seconds for a 13.3-inch panel and 0.05
seconds for a 7.3-inch one in the development container (Floyd-Steinberg
is Pillow's C quantizer), so photos can be rendered live in the poll; no
pre-rendering is needed.
