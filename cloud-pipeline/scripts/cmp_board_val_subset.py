# uso: python cmp_board_val_subset.py LOG_PLACA ESPERADO.txt
# Como cmp_board_val.py, pero para las tramas entregadas (linea DELIVERED de fault_expect). El log puede traer solo
# esas tramas (campana de fallas) o las 535 (en ese caso se toman las del subconjunto).
import os, re, sys
from collections import Counter
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
import numpy as np, tensorflow as tf
H = os.path.expanduser('~'); S = H + '/vffe-sdtest'; D = S + '/cloud64'
log = open(sys.argv[1], 'rb').read().decode('utf-8', 'replace')
idx = []
for l in open(sys.argv[2]):
    if l.startswith('DELIVERED'): idx = [int(x) for x in l.split()[1:]]
b = np.load(D + '/board_val.npz'); NALL = len(b['W']); W = b['W'][idx]; lens = b['L'][idx]
fr = []
for line in log.splitlines():
    m = re.search(r'JPEG frame received: (\d+) bytes', line)
    if m: fr.append({'len': int(m.group(1))}); continue
    m = re.search(r'TinyML OK: cloud_estimate=([0-9.]+)', line)
    if m and fr: fr[-1]['p'] = m.group(1)
if len(fr) == NALL: fr = [fr[i] for i in idx]
n = len(idx)
print('R: frames del log: %d, esperados: %d' % (len(fr), n))
bad = [i for i in range(min(len(fr), n)) if fr[i]['len'] != int(lens[i]) or 'p' not in fr[i]]
if len(fr) != n or bad: sys.exit('R: ABORTO: log desalineado o incompleto (primer frame malo: %s)' % (bad[:1],))
inv = {'%d.%03d' % divmod((q + 128) * 1000 // 256, 1000): q for q in range(-128, 128)}
qb = np.array([inv[fr[i]['p']] for i in range(n)])
w = W.astype(np.int32)
RGB = np.stack([((w >> 11) & 0x1F) << 3, ((w >> 5) & 0x3F) << 2, (w & 0x1F) << 3], -1)
Q = (RGB[:, ::-1, ::-1].astype(np.int16) - 128).astype(np.int8)
it = tf.lite.Interpreter(model_path=D + '/cloud_B_s2_int8.tflite',
    experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
it.allocate_tensors(); i0 = it.get_input_details()[0]; o0 = it.get_output_details()[0]
qr = np.zeros(n, np.int32)
for i in range(n):
    it.set_tensor(i0['index'], Q[i:i + 1]); it.invoke(); qr[i] = int(it.get_tensor(o0['index'])[0][0])
d = qb - qr
print('R: placa == REF en %d de %d (%.1f%%); diferencias placa-REF: %s' % ((d == 0).sum(), n, 100 * (d == 0).mean(), dict(sorted(Counter(d.tolist()).items()))))
print('R: decisiones q>=48 distintas entre placa y REF: %d' % ((qb >= 48) != (qr >= 48)).sum())
