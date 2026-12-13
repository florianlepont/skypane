/*
 * SkyPane companion - calibration-photo-boot.js.
 *
 * A classic script, so the page policy needs no inline script: when the page
 * holds a photo block (the Screen window dialog of a frame that takes a
 * window), it loads the photo form module and attaches it. A page without a
 * block loads nothing more.
 */
if (document.querySelector("[data-calibration-photo]")) {
  import("/static/frame-prep/calibration-photo-form.js").then((form) => form.attachAll(document));
}
