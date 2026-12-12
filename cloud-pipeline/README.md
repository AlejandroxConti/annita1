# cloud-pipeline: filtro de nubes para ANNITA-1 (CloudSEN12, receta B, semilla 2)

Cadena completa del filtro de nubes que corre en el M7 del i.MX RT1176: datos, entrenamiento,
cuantizacion int8, camino de la placa, evaluacion congelada y lote contrastado en hardware.
El firmware esta en `firmware/m7-integration` (rama `cloud-v5`).

## Que hace
- Entrada: JPEG q90 de 64x64 -> tjpgd -> RGB565 -> giro 180 -> int8 (`pixel - 128`).
- Salida: estimacion de fraccion de nube, int8 con escala 1/256 y cero -128.
- Regla B: si `q >= 48` (p >= 0.6875) se **descarta**; por debajo se **transmite todo**.
  La calidad (IQA) y las caracteristicas se calculan e imprimen, pero no deciden.
- Etiqueta: positivo = fraccion de nube (clases 1+2 de `LABEL_manual_hq`, recorte 1:510) >= 0.7.

## Datos
CloudSEN12-high (`csaybar/CloudSEN12-high`, Hugging Face), licencia **CC BY-NC 4.0**.
Aybar et al., "CloudSEN12", Scientific Data 9, 782 (2022). Uso no comercial y con atribucion.
Este repositorio **no** incluye imagenes derivadas (miniaturas, JPEG de lotes, `.npz`) ni los `.keras`.

## Resultados congelados (test evaluado una sola vez)
Protocolo y hashes en `frozen_test/frozen_test_protocol.txt`; salida en `frozen_test/test_eval_DONE.txt`.
n = 975 (204 positivos, 771 negativos).

| Semilla | Umbral | AUC | Recall | FPR |
|---|---|---|---|---|
| 0 | q>=54 | 0.8963 | 0.529 | 0.035 |
| 1 | q>=50 | 0.8995 | 0.593 | 0.040 |
| 2 (desplegada) | q>=48 | 0.9255 | 0.672 | 0.040 |

Tres semillas: AUC 0.9071 +- 0.0161. Semilla 2, bootstrap por ROI: AUC IC95% [0.904, 0.948].

## Lote en placa
`frozen_v5/`: 21 imagenes (`list_lote_v5.txt`), predicciones del PC antes de flashear
(`pred_cloud_v5_antes_de_flashear.csv`) y log de la placa (`run_cloud_v5.log`).
La placa coincide en `q` en 19 de 21; en t011 (48 vs 50) y t018 (82 vs 84) difiere en 2, sin cambiar la decision.
`run_val535.log` es la corrida de los 535 frames de val por la placa (sin errores, 0 fallas de enlace).
Las `t*.jpg` no se incluyen: se regeneran con `scripts/cloud_batch_v5.py`.

## ADVERTENCIA: rutas fijas
Los scripts tienen escrito `D = ~/vffe-sdtest/cloud64` (y `~/vffe-cloud` para el dataset).
Ejecutarlos tal cual **sobrescribe** `.keras`, `.tflite` y `board_*.npz`. Se conservan como se corrieron,
para mantener su procedencia. Para repetir, hazlo en una copia del arbol o cambia `D` y `S`.
Los `.tflite` de `frozen_test/` y `frozen_v5/` son la fuente de verdad (ver `SHA256SUMS`).
Reentrenar puede no dar los mismos bytes.

## Orden de ejecucion (entorno conda `vffe-tf`, ver `env/entorno_vffe.txt`)
1. `dl_cloud.py`: descarga test y train (bandas B2, B3, B4, etiqueta, metadata). El split val se bajo con el
   mismo patron `allow_patterns` (ese comando no se conserva).
2. `mk_thumbs.py CARPETA val,test,train`: miniaturas 64x64 (caja, recorte 1:510) -> `val|test|train.npz` (X, F).
   Verificado: identico, byte a byte, a los originales. `cmp_npz.py` compara.
3. Compilar el decodificador del firmware en PC:
   `T=firmware/m7-integration/src/tjpgd; gcc -O2 -I$T scripts/tj_dump.c $T/*.c -o ~/vffe-sdtest/tj_dump_bin`
   Verificado: mismo RGB565 que el binario original en las 21 imagenes del lote.
4. `mk_boardpath.py` (val, train) y `mk_boardpath_test.py` (test): 8 bits (clip 0..10000 -> 0..255),
   JPEG q90, decodificacion con `tj_dump_bin` -> `board_*.npz` (W, F, L).
5. `exp_bp.py` (recetas, 3 semillas) y `exp_a0.py` (ablacion ideal vs placa); registros en `results/`.
6. `quant_B.py`: cuantizacion int8 -> `cloud_B_s{0,1,2}_int8.tflite`. `check_B.py`: control de los modelos int8.
7. `mk_cc.py MODELO.tflite CARPETA`: genera `water_land_model_data.cc` y verifica ida y vuelta.
8. `frozen_test/eval_test_once.py`: evaluacion en test (una sola vez; deja `test_eval_DONE.txt`).
9. `patch_v5.py`: parche de `main.c` (ya aplicado en el firmware). `cloud_batch_v5.py` arma el lote y su CSV;
   `cmp_cloud2.py` y `cmp_board_val.py` comparan los logs de la placa con las predicciones.
10. `diag_q.py`: diagnostico de `q`.

## Entorno
`env/entorno_vffe.txt` (versiones de Python, paquetes, west, toolchain) y `env/zephyr_local.diff`
(parche local a Zephyr, 13 lineas).
