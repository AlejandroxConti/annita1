# Annita-1

Onboard image triage for small satellites, running on the PHYTEC phyBOARD-RT1170 (NXP i.MX RT1176, Cortex-M7 + Cortex-M4, Zephyr).

Each frame is scored before it is transmitted and gets one of three outcomes: discard, compress further, or transmit. The point is to spend downlink bandwidth only on frames worth sending.

![Pipeline](docs/annita1_pipeline_diagram.svg)

Live replay of a recorded run: `https://AlejandroxConti.github.io/annita1/console/` (cloud filter, 535 validation frames on the board; earlier water/land replay: `https://AlejandroxConti.github.io/annita1/console-water-land/`)

## Pipeline (`firmware/m7-integration`)

1. The Cortex-M4 receives each JPEG over UART and checks its CRCs
2. JPEG decode (TJpgDec) and 180 degree rotation on the PXP
3. Cloud-fraction estimate: int8 CNN trained on CloudSEN12+, TFLite Micro with CMSIS-NN
4. Gate: `q >= 52` discards the frame, anything below is transmitted (downlink is simulated)

Image quality and classical features are computed and printed, but do not decide. The earlier water/land
pipeline with the Science Value Score (Conti Algorithm SVS) remains in `firmware/m7-processing`.

**Version note.** `firmware/m7-integration` now runs a cloud filter instead of steps 4 and 5: an int8 CNN trained on
CloudSEN12+ (CC0) estimates the cloud fraction of each 64x64 frame, and a frame is discarded when the model output is
`q >= 52` (estimate >= 0.703125); below that gate everything is transmitted (rule B). Quality and features are still
computed and printed, but they no longer decide. `firmware/m7-processing` keeps the water/land classifier and the SVS
described above. Data, training, quantization, test protocol and results of the cloud filter are in
[`cloud-pipeline/`](cloud-pipeline/README.md).

The build submitted to the PHYTEC/NXP design contest (28 Sep 2026), before the cloud filter and link protocol v2, is tag `contest-submission`.

The camera is an ESP32-S3 with an OV5640. It is a stand-in sensor; nothing in the pipeline depends on it.

## Repository layout

```
firmware/m7-processing/       Cortex-M7 app: decode, PXP, IQA, features, TinyML, SVS (standalone, own UART)
firmware/m7-integration/      Cortex-M7 app: starts the M4, reads its frames from shared memory, same pipeline
firmware/m4-acquisition/       Cortex-M4 app: UART frame receiver
esp32/camera-firmware/         Arduino sketch: capture, JPEG, framed UART output
docs/                          Write-up, diagrams, replay page
cloud-pipeline/                Cloud filter: scripts, frozen models and logs (sha256), test protocol and results
firmware/link-v2/              Link protocol v2: single-header parser/encoder, host fault-injection tests
```

## Camera link

The ESP32 sends a JPEG roughly every 2 s over UART, 115200 8N1, in a framed protocol (v2) with a header CRC,
a payload CRC16 and a sequence number:

```
AA 55 | VER | TYPE | SEQ(2) | LEN(2) | HCRC8 | PAYLOAD | CRC16(2)
```

The parser lives in `firmware/link-v2/annita_link.h`, a single header shared by the M4, the ESP32 sketches and the
host tests. The M4 publishes a frame to shared memory only after both CRCs match, abandons a frame if the line is
silent for 100 ms, and counts rejected headers, bad CRCs, timeouts and missing or duplicate sequence numbers. Details,
the host fault-injection comparison against the old XOR8 protocol and the board regression are in
[`firmware/link-v2/README.md`](firmware/link-v2/README.md). Protocol v1 (XOR8) is at tag `cloud-filter-v5`.

## Starting the M4 from the M7

`firmware/m7-integration` starts the M4 this way. `firmware/m7-processing` does not start the M4 and does not use IPC.

The M4 image is built separately, embedded in the M7 app as a C array, copied to RAM at boot and released from reset:

```c
memcpy((void *)M4_BOOT_ADDRESS, g_m4_image, g_m4_image_len);
sys_cache_data_flush_range((void *)M4_BOOT_ADDRESS, g_m4_image_len);

IOMUXC_LPSR_GPR->GPR0 = IOMUXC_LPSR_GPR_GPR0_CM4_INIT_VTOR_LOW(M4_VTOR_ADDRESS >> 3u);
IOMUXC_LPSR_GPR->GPR1 = IOMUXC_LPSR_GPR_GPR1_CM4_INIT_VTOR_HIGH(M4_VTOR_ADDRESS >> 16u);

SRC->CTRL_M4CORE = SRC_CTRL_M4CORE_SW_RESET_MASK;
SRC->SCR |= SRC_SCR_BT_RELEASE_M4_MASK;
```

Things that cost time and are worth knowing if you do the same on this board:

- The M4 `.bin` is built with `CONFIG_ROM_START_OFFSET=0x2000`, so the vector table sits at the load address plus `0x2000`, not at the start of the blob. Pointing VTOR at the base gives a core that never runs.
- Flush the M7 data cache after the copy. The M4 reads RAM directly and can otherwise see stale bytes.
- The reset write to `SRC->CTRL_M4CORE` before `BT_RELEASE_M4` mirrors what Zephyr's own `second_core_boot()` does. Without it the M4 booted unreliably.
- A byte array holding the TFLite model needs `alignas(16)`. Unaligned, `AllocateTensors()` hangs with an unaligned-access fault.
- `CONFIG_HEAP_MEM_POOL_SIZE` defaults to 0 here, which makes `ipc_service_open_instance()` fail with `-ENOMEM`. (Only relevant to the earlier IPC-based attempt.)
- With the shared-memory hand-off, invalidate the cache on the M7 side before reading what the M4 wrote.
- M4 writes did not reach the RAM the M7 reads until the M4's system cache (LMEM) was managed explicitly. The M4 now keeps it enabled and cleans the shared region by range (`L1CACHE_CleanInvalidateSystemCacheByRange`) in two steps: data and metadata first, then `frameseq`. Disabling the M4 system cache also worked. The exact mechanism was not isolated by a direct measurement; this is the explanation consistent with the observed contrast.

## Build

The commands below build the integration (M4 embedded in `m7-integration`). `m7-processing` does not embed the M4: skip the `xxd` step and build it directly. `firmware/rebuild_integration.sh` automates the integration build but contains paths from the author's machine (`~/vffe-rt1170`), so adapt it before use. A build from a clean copy of the repo (M4 and M7, with `m4_image_data.c` generated by `xxd`) produced binaries byte-identical to the ones tested on the board.

The apps were built inside a PHYTEC `zephyr-phytec-application` west workspace, each one under `my_apps/`. Board targets are `phyboard_atlas/mimxrt1176/cm4` and `phyboard_atlas/mimxrt1176/cm7`.

```bash
# M4
west build -b phyboard_atlas/mimxrt1176/cm4 -d build_m4 my_apps/m4-acquisition

# embed the M4 binary in the M7 app (generated file, not committed)
(cd build_m4/zephyr && xxd -i zephyr.bin) \
  | sed -E 's/^unsigned char [A-Za-z0-9_]+\[\]/unsigned char g_m4_image[]/; s/^unsigned int [A-Za-z0-9_]+ =/unsigned int g_m4_image_len =/' \
  > my_apps/m7-integration/src/m4_image/m4_image_data.c

# M7
west build -b phyboard_atlas/mimxrt1176/cm7 -d build my_apps/m7-integration
west flash -d build
```

## Measured results

The table below describes the earlier water/land build (EuroSAT). Results of the cloud filter are in
[`cloud-pipeline/README.md`](cloud-pipeline/README.md).

| | |
|---|---|
| JPEG on the ESP32 | 307,200 B raw to about 3.5 kB, ~135 ms per frame |
| M7 stage timings | decode 10-18 ms, IQA ~65 ms, features ~15 ms, inference ~12 ms |
| Classifier | 98.44% int8 accuracy, EuroSAT water vs. land |
| 80 frames | 75 discarded, 5 compressed, 0 transmitted in full: 254,921 B saved, 8,408 B sent |
| 415 frames, 19.6 min | no gaps or drift, 1,684,392 B saved (317 discarded, 97 compressed), land and water scenes swapped several times during the run |
| M4 to M7 hand-off | final configuration: 333 frames received by the M4 and 333 processed by the M7 in ~14 min, with 0 UART errors, 0 checksum failures and 0 skipped/torn/busy frames (static scene, all discarded). An earlier variant with the M4 system cache disabled: 491/491 in ~22 min |

The 80-frame and 415-frame rows, the ESP32 JPEG figures and the stage timings come from earlier runs; they have not been re-verified against logs of the current firmware.

## Status

- Cloud filter (`firmware/m7-integration`): int8 model trained on CloudSEN12+ (recipe B, seed 2), threshold `q >= 52`
  chosen on validation. Test on PC (n = 975): AUC 0.9200, recall 0.670, FPR 0.054. These 975 images had already been used
  to evaluate the previous model, so this is not an untouched test set.
- Cloud filter on the board: a 21-image batch matched the values written before flashing; 535 validation frames were all
  received with no link errors and no decision different from the PC (recall 0.722, FPR 0.050).
- Link protocol v2 (`firmware/link-v2`): 535 validation frames (previous cloud model) through the new M4 parser give identical `q`, length and
  action; every error counter stays at 0 (`rx` includes 231 start-up bytes that are not frames). Host fault injection (20 000 trials
  per case) shows no corrupt frame accepted. On the board, a 200-frame campaign that damages 1 frame in 5 on purpose gives exactly the expected counters and no corrupt frame accepted.
- `firmware/m7-integration` + `firmware/m4-acquisition` run as one loop: the M4 owns LPUART5 and validates frames (header CRC8 + payload CRC16, ping-pong buffers), the M7 copies them from shared memory with a sequence re-check and runs the pipeline. A ~14 minute run processed 333 of 333 frames with all error counters at 0 (that run used protocol v1).
- That run used a nearly static scene, so every frame was discarded. It validates the transport, not the SVS.
- In the earlier water/land build, the compress branch was exercised with a blue object in front of the camera (water probability 0.98-0.99). That is a functional demonstration, not an evaluation of the classifier: it may be reacting to color. A labeled test set is still needed.
- `firmware/m7-processing` runs the same pipeline standalone, receiving on its own LPUART5 (118 consecutive frames, 0 checksum failures).
- Fixed: the M7 parser summed the payload bytes while the ESP32 and the M4 use XOR, so it rejected almost every frame.
- Open: root cause of the M4 cache incoherence (see above), and the origin of 231 start-up bytes that the M4 counts but are not frames (protocol v2 and its fault campaign are done, see `firmware/link-v2/README.md`).
- Ideas for later: extra SVS terms (battery, contact window), more classes, other payload types, fault injection and an external watchdog.

## License

The original code in this repository is released under the Apache License 2.0 (see `LICENSE`). Exceptions:

- TJpgDec (`tjpgd.c`, `tjpgd.h`, `tjpgdcnf.h`) is by ChaN and keeps its own license header.
- `esp32/camera-firmware` is adapted from a vendor LVGL/Arduino_GFX camera example. The original terms of that example
  apply to the parts derived from it; this repository's license does not cover them. `lv_conf.h` is the LVGL configuration
  template, and LVGL is distributed under its own license.
- The current cloud model was trained on CloudSEN12+ (CC0 1.0); the sample images in `cloud-pipeline/figures` contain
  modified Copernicus Sentinel data 2019, 2020.
- The previous cloud model and its results (`cloud-pipeline/frozen_test`, `cloud-pipeline/frozen_v5`, earlier tags and
  history) come from CloudSEN12-high (CC BY-NC 4.0, Aybar et al. 2022) and keep that non-commercial restriction.

## Notes

`esp32/camera-firmware` is adapted from a vendor LVGL camera example; the framed UART output and JPEG path are additions. TJpgDec is by ChaN and keeps its own license header.

Built for the PHYTEC / NXP phyBOARD-RT1170 Design Contest.
