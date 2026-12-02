# server/fixtures/frame_set — Provenance

## `partition-table-fw-v1.2.2.bin`

- **Source:** the `partition-table-fw-v1.2.2.bin` asset of the published
  firmware release `fw-v1.2.2`, downloaded with `gh release download` into
  an empty scratch directory and copied here unchanged.
- **Size:** 3072 bytes (0xC00, the partition table region).
- **SHA-256:** `2757bae8f837c4c458b32babf7c5191a3b7f71c8be0c7d6a1fbb9b5eecb70828`
- **What it is:** the binary table that `firmware/partitions.csv` produces
  (nine 32-byte slots: eight partitions, then the MD5 entry, then `0xFF`
  padding to 0xC00). It is the input the frame-set parser is tested against:
  `nvs` 0x9000/0x6000, `otadata` 0xf000/0x2000, `phy_init` 0x11000/0x1000,
  `nvs_keys` 0x12000/0x1000, `secret` 0x13000/0x3000, `factory`
  0x20000/0x250000, `ota_0` 0x270000/0x250000, `ota_1` 0x4c0000/0x250000.
- **Not a secret:** a release asset anyone can download.
- **Drift check:** a test compares the offsets the parser reads from this
  file with the rows of `firmware/partitions.csv`, so a change of the CSV
  that is not reflected here fails the suite.
