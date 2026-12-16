# server/assets/setup — Provenance

## `casing-back-1200x1600.png`, `casing-back-800x480.png`

- **Origin:** made in this project, no third-party content. A straight-on
  render of the enclosure's back from this repository's own CAD files
  (`hardware/cad/`), dithered to black and white for the panel. It is the
  same render as the welcome screen mockup Florian approved on 15 Dec 2026.
- **Local modifications:** cropped to the frame's outline, at 462x622 for
  the 1200x1600 panel and 280x376 for the 800x480 panel. The welcome
  screen's red ring and yellow switch were removed, and the switch is drawn
  plain white. The image is reduced to two colours (white, and black for
  everything else).
- **Use:** `server/plane/render/giant/setup_screen.py` (`Casing`, parts
  `back` and `back_ink`). It is cut into firmware masks by
  `firmware/tools/gen_fault_screen.py --setup-all` for the hint screen.
- **Licence:** same as the repository.
