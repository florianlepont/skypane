# Summary: stay awake on USB

Implemented as planned. Host tests pass (`test_usb_hold`); log contract,
production config, function size and comment-history checks pass locally.
The ESP-IDF build was not run in the authoring container (no Docker); CI's
firmware workflow builds both boards. Not yet checked on the EE04.
