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
`rx=807556` (= 804346 + 535 x 6 bytes of header and CRC), all error counters 0, `seqgap=0`, `lastseq=534`, longest
gap between bytes inside a frame 87 us (one byte at 115200 baud). Log: `cloud-pipeline/results/run_val535_link2.log`.
Build hashes: `BUILD_HASHES.txt`.

Not yet done: fault injection on the real link, and a hardware run of `esp32/camera-firmware` (it compiles).
