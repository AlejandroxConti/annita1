# Link protocol v2 (ESP32 -> M4)

    AA 55 | VER | TYPE | SEQ(2,LE) | LEN(2,LE) | HCRC8 | PAYLOAD (LEN bytes) | CRC16(2,LE)

- `HCRC8`: CRC-8 (poly 0x07) over `VER..LEN`. A damaged length or a false `AA 55` is rejected in the header,
  and the 7 header bytes are rescanned in case a real frame starts inside them.
- `CRC16`: CRC-16/CCITT-FALSE over `VER..LEN` and the payload.
- `SEQ`: 16-bit sequence number; the M4 counts missing frames (`seqgap`), duplicates and sender restarts.
- Inter-byte timeout in the M4: 100 ms (a frame in progress is abandoned if the line goes silent).

`annita_link.h` is a single header (encoder, CRC and parser, no hardware access). The same file is used by
`firmware/m4-acquisition/src/`, `esp32/sd-replay/` and `esp32/camera-firmware/`; the copies must stay identical
(`cmp firmware/link-v2/annita_link.h <copy>`).

## Host tests (`test/test_link.c`)

    cd test && gcc -O2 -Wall -Wextra -I.. test_link.c -o test_link && ./test_link 20000

Protocol v1 (XOR8, the previous M4 parser) against v2, 20 000 trials per row, three frames A, B, C and the fault
acting on B. Each cell: corrupt frames accepted / times A or C was lost.

| Fault | v1 (XOR8) | v2 (CRC16) |
|---|---|---|
| 1 bit in the payload | 0 / 0 | 0 / 0 |
| burst of 2-16 bytes | 93 / 0 | 0 / 0 |
| 1-4 random bytes | 80 / 0 | 0 / 0 |
| two adjacent bytes swapped | 20000 / 0 | 0 / 0 |
| 1 byte lost | 74 / 20000 | 0 / 0 |
| 1 byte inserted | 72 / 74 | 0 / 0 |
| truncated frame | 60 / 20000 | 0 / 0 |
| 1 bit in the header | 22 / 4861 | 0 / 0 |
| noise between frames | 0 / 164 | 0 / 0 |

Also: none of the 600 single-bit flips of a v2 frame (64-byte payload) is accepted; 50 M random bytes produce no accepted frame.
The payloads are random bytes, not real JPEGs, and v1 is a re-implementation of the old parser logic.

## Board regression

The 535 validation frames through `esp32/sd-replay` (v2) and the new M4: `q`, length and action of every frame
are identical to the run with the previous link (`cloud-pipeline/frozen_v5/run_val535.log`). Final counters:
`rx=807556` (the frames account for 807325 bytes; see the start-up bytes note below), all error counters 0, `seqgap=0`, `lastseq=534`, longest
gap between bytes inside a frame 87 us (one byte at 115200 baud). Log: `cloud-pipeline/results/run_val535_link2.log`.
Build hashes: `BUILD_HASHES.txt`.

## Fault injection on the real link

`esp32/sd-replay-faults` replays the first 200 validation images and damages 1 frame in 5 on purpose, cycling through six
faults: one bit flipped, a 4-byte burst, one byte dropped, one byte inserted, the frame cut in half, and noise with false
`AA 55` before the frame (40 frames, 7/7/7/7/6/6 per kind). The plan is deterministic (`fault_plan.h`), so the counters the
M4 must show are computed beforehand on the PC (`test/fault_expect.c` runs the same parser over the exact byte stream) and
compared with the board (`test/check_faults.py`).

Result (log `cloud-pipeline/results/run_faults200.log`, expected values `cloud-pipeline/results/fault_expected.txt`): the 9
link counters match exactly (`badcs` 21, `badhdr` 12, `timeout` 13, `seqgap` 33, the rest 0). 166 frames reach the M7: the
160 undamaged ones and the 6 frames preceded by noise, which are delivered intact. The 34 frames altered in transit were all
rejected and none was accepted corrupt. `q`, length and action of the 166 delivered frames are identical to the clean run,
and the UART and M7 error counters stay at 0.

Start-up bytes: in every run since protocol v1 the M4 counts 231 bytes more than the sum of the frame sizes (v1: 804346 vs
804115; v2: 807556 vs 807325; campaign: 300076 vs 299846). They arrive once, at the start, and cause no parser event. Their
source is not determined (a test with an empty ESP32 sketch did not settle it), so `check_faults.py` takes the offset as an
argument.

A second run, not planned (the 535 validation images, 107 of them damaged, on a build without the CMSIS-NN kernels, which does
not touch the link), also matched every counter computed beforehand: `badcs` 54, `badhdr` 34, `timeout` 36, `seqgap` 89, 445
frames delivered with the expected content, and `rx` exact once the 231 start-up bytes are added. Log:
`cloud-pipeline/results/run_val535_nocmsis_faultsketch.log`.

Not covered: UART overrun/framing errors were not provoked, and each damaged frame carries a single fault.

## Camera sketch on hardware

`esp32/camera-firmware` (OV5640 camera, protocol v2) against the same M4/M7 build for 86 consecutive frames (about 3 minutes,
live scene): `m4 seq=86`, `m7 ok=86`, `lastseq=85`; `badcs`, `badlen`, `badhdr`, `badver`, `badtype`, `timeout`, `seqgap`,
`seqdup`, `seqreset` and the UART error counters all 0; longest gap between bytes inside a frame 87 us. Log:
`cloud-pipeline/results/run_camera_v2.log`. This checks the link, not the classifier: the model was trained on Sentinel-2
thumbnails and a camera scene is a different kind of image.

The JPEGs printed by the ESP32 monitor were 5.6 to 7.3 kB, close to the 8000-byte limit the sketch enforces. A larger image is
skipped on the ESP32 without advancing the sequence number, so it would not show up as a gap.
