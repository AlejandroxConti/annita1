# cloud-pipeline: on-board cloud filter for ANNITA-1

A small int8 CNN running on the Cortex-M7 of an i.MX RT1176 estimates the cloud fraction of each image
and decides whether to discard or transmit it. This folder holds the data pipeline, training,
quantization, frozen evaluation and hardware checks. Firmware: `firmware/m7-integration` (branch `cloud-cc0`).

The current model is trained and evaluated only on **CloudSEN12+ (CC0)**.

![Validation examples](figures/examples.png)

Validation images, picked by a fixed rule (evenly spaced by model output within each outcome).
`f` is the labelled cloud fraction, `q` the model output. Brightened for display.
Contains modified Copernicus Sentinel data 2019, 2020.

## How it works
- Input: 64x64 JPEG (q90) -> tjpgd -> RGB565 -> 180 degree rotation -> int8 (`pixel - 128`).
- Output: cloud fraction estimate, int8, scale 1/256, zero point -128.
- Rule: `q >= 52` (p >= 0.703125) discards the frame; anything below is transmitted.
- Positive class: labelled cloud fraction (thick + thin) >= 0.7.
- Model: 23,872 bytes, TFLite Micro with CMSIS-NN. Arena 22,996 bytes. Firmware flash region 202,164 bytes.

## Data
`tacofoundation/cloudsen12-l1c` (Hugging Face), CloudSEN12+, `high` labels, 509x509, bands B4, B3, B2.
Splits: 8,490 train, 535 validation, 975 test. Dataset license: CC0 1.0. Please cite the CloudSEN12+ authors.
The underlying imagery is Copernicus Sentinel-2.

## Results
Seed 2 was chosen by the highest int8 AUC on validation. Each threshold is the lowest `q` with
FPR <= 0.05 on validation. Test protocol and predictions were committed before evaluation.

| Seed | Threshold | Val AUC | Test AUC | Test recall | Test FPR |
|---|---|---|---|---|---|
| 0 | q>=52 | 0.9121 | 0.9109 | 0.619 | 0.048 |
| 1 | q>=47 | 0.8969 | 0.8937 | 0.548 | 0.048 |
| **2 (deployed)** | q>=52 | 0.9233 | 0.9200 | 0.670 | 0.054 |

Test: 975 images, 197 positives. Seed 2, bootstrap by region, 95% CI: AUC 0.894 to 0.942,
recall 0.603 to 0.738, FPR 0.037 to 0.072.

**Caveat:** this is not an untouched test set. The same 975 images had been used to evaluate the previous
model; CloudSEN12+ has revised labels.

## On the board
- 535 validation frames over the UART link: all received, no link errors. `q` equals the PC value on
  523 of 535 (differences of at most 2), with **no different decisions**. Recall 0.722, FPR 0.050.
- 21-frame batch: every `q` and decision matched the values written before flashing.
- On the validation set the rule discards 104 of 535 frames and 20.2% of the JPEG bytes.
- The 975 test images have **not** been run on the board with this model.

Evidence is in `frozen_test_plus/`.

## Measured with the previous model only
The previous model used CloudSEN12-high (CC BY-NC 4.0). These results have **not** been repeated with the
current one. Details (in Spanish) are in [README_v1_es.md](README_v1_es.md).
- Timing: median JPEG decode 868 us, inference 3617 us, about 6.8 ms of active CPU per frame.
- Removing CMSIS-NN did not change any `q`, so it does not explain the board/PC differences.
- Blur and contrast loss raise false discards; strong noise makes the model miss most clouds.
- Contact-window simulation: filtering plus a value-ordered queue delivered more clear area on a scarce link.

The previous model, its images and logs keep the non-commercial restriction.

## Reproducing
Scripts ending in `_plus` build the current model and write to `~/vffe-cloud12p`:
`mk_thumbs_plus.py`, `mk_boardpath_plus.py`, `mk_boardpath_test_plus.py`, `exp_bp_plus.py`,
`quant_B_plus.py`, `cloud_batch_plus.py`, `cmp_board_val_plus.py`.
Reading the data needs `tacoreader==0.5.3`, `aiohttp` and `rasterio`. The board path also needs
`~/vffe-sdtest/tj_dump_bin` (see README_v1_es.md). Paths are fixed in the scripts.
Retraining may not produce identical bytes.
