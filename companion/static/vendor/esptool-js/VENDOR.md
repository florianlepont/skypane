# companion/static/vendor/esptool-js - Vendor Provenance

## `bundle.js` / `LICENSE`

- **Upstream:** esptool-js 0.7.1, https://github.com/espressif/esptool-js
  (maintained by Espressif).
- **Source:** the npm tarball
  `https://registry.npmjs.org/esptool-js/-/esptool-js-0.7.1.tgz`, downloaded
  with curl on 2026-12-02 and extracted in an empty scratch directory. No
  package manager was run; the repository has no `package.json`, lockfile or
  `node_modules`. The tarball's SHA-512 integrity string
  (`vw1isT5ROHgpRmMG3y6B81dceeZ7O1WhF1x05qFbAlH8N0N/pOQqODzJLA+36lCbOXCw06iA4CWctyrQQ7VeSA==`)
  was compared with the value the registry publishes for 0.7.1 before anything
  was copied. The package has no install script.
- **Upstream paths:** `package/bundle.js`, `package/LICENSE`
- **Licence:** Apache-2.0. The licence text travels with the code as
  `LICENSE`. The bundle carries two further libraries inside the one file,
  each with its own licence header: pako (MIT and Zlib) and atob-lite (MIT).
- **Local modifications:** none; the files are byte-for-byte copies.

| File | Bytes | SHA-256 |
|------|-------|---------|
| `bundle.js` | 315949 | `d6a4b0b7c9b747a7370cfa976164a962f56332d5faa7c3b45cdb95a2a8b1d456` |
| `LICENSE` | 11365 | `1c25f29242785d63e9adb0be7fdc137551dfbbc0756b622fcd26d9cd7de3a4f3` |

`VENDOR.md` itself is served as plain text next to the other two files; its
bytes are not pinned because it is documentation, not code.

## Scan result (2026-12-02)

`bundle.js` is one self-contained ES module. It contains none of `eval(`,
`new Function`, `XMLHttpRequest`, `fetch(`, `sendBeacon`, `WebAssembly`,
`document.write`, `importScripts`, `new Worker`, `localStorage`,
`sessionStorage`, `indexedDB` or `navigator.serial`, and it has no dynamic
`import(` and no WebSocket. The only URL in it is the pako project link in a
licence header. Its Content-Security-Policy needs are covered by the default
policy of the companion: the module is a same-origin script and it makes no
request.

It mentions `navigator.usb` twice, for a WebUSB transport class
(`WebUSBSerialPort`) that no SkyPane module constructs; SkyPane hands the
loader a Web Serial port instead. It mentions `navigator.clipboard` once, in a
trace-copy helper that only runs when tracing is switched on, which SkyPane
never does: tracing hex-dumps every transferred byte, so the transport is
always built with it off.

`companion/test_vendored_esptool_js.py` repeats the hash check and the scan on
the served bytes.

## Why 0.7.1

It is the latest release at the time of vendoring, and the version the
frame-preparation flow was proven against.

## Upgrade note

Download the new tarball from the npm registry into an empty directory,
compare its SHA-512 integrity string with the registry value, copy the two
files unmodified, record the new sizes and SHA-256 values here and in
`companion/test_vendored_esptool_js.py`, re-run the scan (including a search
for new network, worker, storage and dynamic-code primitives), and re-run the
companion browser tests that drive the library against the simulated chip.
