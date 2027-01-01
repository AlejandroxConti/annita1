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

## Linea base de recursos (placa, 535 frames de val)
Firmware `cloud_v5` con contadores de ciclos (`scripts/patch_prof.py`, copia `cloud_v5_prof`), compilado con `-Os`
(`CONFIG_SIZE_OPTIMIZATIONS=y`). Contador de SysTick a 996 MHz (el reloj coincide con el de la PC: mediana de 2,0000 s entre
650 latidos de 2 s). Los `printk` de cada etapa quedan fuera. Los 535 frames dieron `q`, largo y accion identicos a
`frozen_v5/run_val535.log`. Registro: `results/run_val535_prof.log`; resumen: `scripts/prof_stats.py`.

| Etapa | Mediana | Max |
|---|---|---|
| Decodificacion JPEG | 868 us | 1207 us |
| Giro PXP (hardware) | 116 us | 227 us |
| Giro PXP (con espera `k_msleep(1)`) | 1146 us | 1308 us |
| IQA (no decide) | 1797 us | 1933 us |
| Caracteristicas (no deciden) | 289 us | 340 us |
| TinyML: entrada | 75 us | 112 us |
| TinyML: invoke | 3617 us | 3889 us |

CPU activa por frame con el PXP en hardware: mediana 6,8 ms (max 7,3 ms), unos 0,34 % de un periodo de 2 s. Memoria: arena de
TFLite Micro 22 996 de 57 344 B. Firmware validado (`build_cloud_v5`): text 161 544 B + data 39 930 B (201 474 B en flash)
y bss 889 535 B; los contadores de la copia de perfilado suman 332 B de text y 32 B de bss.
Falta la energia por frame (requiere amperimetro).

## Hipotesis CMSIS-NN (refutada)
La placa difiere del emulador (TFLite Python, BUILTIN_REF) en +-1 o +-2 en `q` en 22 de 535 imagenes, sin cambiar ninguna
decision. Se atribuyo a los kernels CMSIS-NN de TFLM. Prueba: una copia del firmware con
`CONFIG_TENSORFLOW_LITE_MICRO_CMSIS_NN_KERNELS=n`, que no enlaza ninguna funcion `arm_*_s8` (text 125 252 B contra
161 696 B). En las 445 imagenes de val que llegaron en esa corrida (el sketch cargado era el de fallas, ver `firmware/link-v2`),
la placa sin CMSIS-NN da **el mismo `q`** que con CMSIS-NN en las 445, y las diferencias contra el emulador son identicas:
426 de 445 iguales, `{-2: 4, -1: 7, 1: 2, 2: 6}`, 0 decisiones distintas. CMSIS-NN no explica la desviacion; su causa no esta
determinada (queda por probar si viene de la implementacion de los operadores de TFLM frente a la del emulador). No se midio
el tiempo de inferencia sin CMSIS-NN. Log: `results/run_val535_nocmsis_faultsketch.log`; esperado: `results/fault_expected535.txt`;
script: `scripts/cmp_board_val_subset.py`.

## Test en la placa (confirmacion de despliegue)
El test se evaluo una sola vez en el PC (`frozen_test/`). Esta corrida es una segunda mirada, declarada y posterior, para
confirmar el despliegue; no cambio ni el modelo ni el umbral. Las 975 imagenes de test, reproducidas desde la SD por el mismo
enlace UART, con el firmware final (el del renombrado de identificadores; `zephyr.bin` sha256
`c47c4ed81d1fc8d43b2eab15d5e7024f55910d6f31dbb1116f426166ddea97bc`, identico al de la regresion de val):

- 975 de 975 frames recibidos, todos los contadores del enlace en 0, `rx` exacto (1 493 230, con los 231 bytes de arranque).
- Placa igual al emulador (REF) en 944 de 975 (96,8 %); diferencias placa-REF `{-2: 13, -1: 9, 1: 6, 2: 3}`; 1 decision distinta.
- Con q >= 48: placa recall 0,667, FPR 0,040, AUC 0,9255; PC (REF) recall 0,672, FPR 0,040, AUC 0,9255.

Log: `results/run_test975.log`; script: `scripts/cmp_board_test.py`.

## Respuesta de la calidad y del clasificador a degradaciones (PC)
Las 535 imagenes de val se degradaron de 13 formas y pasaron por el mismo camino que la placa (JPEG, `tj_dump_bin`, RGB565); la
linea base reproduce `board_val.npz` en las 535. La calidad se calcula con `scripts/iqa_port.py`, validado contra los valores que
imprime la placa (535 de 535). Tabla completa en `results/iqa_degradations.txt` (medianas; el clasificador con q >= 48 sobre las
mismas imagenes degradadas). Se corre con `cd scripts && python iqa_degradations.py`.

- La calidad baja con el borroneo (19,6 en la linea base, 8,6 con sigma 1,0), con la perdida de contraste (3,6 con x0,25) y,
  menos, con una compresion JPEG mas fuerte (13,6 con q20).
- Sube con el ruido (39,8 con sigma 5, 65,6 con sigma 10), porque la varianza del Laplaciano no distingue ruido de detalle. Es un
  limite del indicador, anticipado antes de ver el resultado.
- El clasificador no se entreno con degradaciones. El borroneo y la perdida de contraste suben los descartes erroneos (FPR 0,048
  en la linea base, 0,237 con borroneo sigma 1,0, 0,235 con contraste x0,25); el ruido lo hace ver casi todo como despejado
  (recall 0,678 en la linea base, 0,042 con sigma 10).
- Limites: miniaturas de 64x64 (un sigma de borroneo de 1 px equivale a mucho mas en la imagen original), una sola realizacion de
  ruido por imagen, y no se midio la relacion de la calidad con la etiqueta de nubes, que podria ser fuerte porque las nubes son
  suaves; por eso no se probo usarla para proteger el filtro.

## Ventanas de contacto: simulacion de politicas (PC)
Escenario de referencia, con supuestos propios y no medidos: orbita de 95 min, un contacto de 8 min por orbita, una imagen cada
10 s y cola de 2 MB; bajada de 9,6 kbps (variantes: 38,4 kbps, 8 MB y un pase cada 3 orbitas). Cada orbita se arma con 570 imagenes
tomadas al azar de las 535 de val, con su tamano JPEG real (miniaturas de 64x64), una semilla, 40 orbitas y 3 de arranque. El valor
de una imagen es su area despejada, 1 menos la fraccion real de nube. Cinco politicas: sin filtro en orden de llegada; filtro
(q >= 48) en orden de llegada; filtro mas cola por valor (valor = 1 menos la estimacion del modelo; si no hay espacio sale lo de
menor valor); sin filtro con cola por valor; y un techo que ordena por la nube real. Tabla completa en
`results/contact_window_sim.txt`; script `scripts/contact_window_sim.py`.

- Enlace escaso (9,6 kbps, 2 MB, un pase por orbita): de 354 de area despejada generada por orbita llegan 235 sin filtro (66 %),
  271 con filtro en orden de llegada (77 %) y 302 (85 %) con cola por valor, con o sin filtro; el techo es 312. Los bytes de nube
  en lo transmitido bajan de 22,7 % a 4,7 %. Con un pase cada 3 orbitas: 76, 89 y 129 (techo 138).
- Enlace abundante (38,4 kbps): sin filtro se entrega todo (351); el filtro pierde 22 (6 %) por sus descartes erroneos y ahorra
  el 19 % de las imagenes.
- La cola por valor sin compuerta iguala a la que la conserva cuando el enlace es escaso y entrega todo cuando sobra: en los cuatro
  escenarios no entrego menos area despejada que ninguna otra politica realizable. Pierde mas area despejada por falta de espacio
  (45 contra 21 en el primer escenario), que de todos modos no llegaba a transmitirse. La simulacion no modela el costo de transmitir
  bytes (energia), que es lo que la compuerta ahorra cuando el enlace sobra.
- Limites: las imagenes de cada orbita son independientes (en vuelo la nubosidad se correlaciona a lo largo de la traza), una sola
  semilla, y la definicion de valor es propia.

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
