# Quick task: keep the frame awake while a computer is attached over USB

Owner request (2026-12-13): after a flash, RESET lights the LED for about half
a second and the frame deep-sleeps, so the serial port disappears before the
Mac can flash, provision or read it.

- New pure module `firmware/main/usb_hold.{h,c}` + host test.
- `enter_deep_sleep()` waits awake (LED lit, watchdog fed) while
  `usb_serial_jtag_is_connected()` is true, up to the planned sleep, then deep
  sleeps the remaining time (min 1 s). Charger/power bank: no SOF, unchanged.
- Kconfig `SKYPANE_USB_HOLD_AWAKE`, default y. VENDOR.md updated.
- Verification: host tests, CI builds both boards, bench check on the EE04.
