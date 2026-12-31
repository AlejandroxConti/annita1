import os, math, hashlib, shutil
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
import numpy as np
import tensorflow as tf
from sklearn.metrics import roc_auc_score
H = os.path.expanduser('~'); S = H + '/vffe-sdtest'; D = H + '/vffe-cloud12p'
JPG = D + '/bp_val_jpg'; SD = D + '/sd_cloud'; MODEL = D + '/cloud_B_s2_int8.tflite'
GATE_Q = 52
os.makedirs(SD, exist_ok=True)
b = np.load(D + '/board_val.npz'); W = b['W']; lens = b['L']; N = len(W)
f = b['F'][:, 0] + b['F'][:, 1]; y = f >= 0.7
it = tf.lite.Interpreter(model_path=MODEL,
    experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
it.allocate_tensors()
i0 = it.get_input_details()[0]; o0 = it.get_output_details()[0]

def run(a):
    x = (a.astype(np.int16) - 128).astype(np.int8)[None]
    it.set_tensor(i0['index'], x); it.invoke()
    return int(it.get_tensor(o0['index'])[0][0])

R = []
for n in range(N):
    w32 = W[n].astype(np.int32)
    rgb = np.stack([((w32 >> 11) & 0x1F) << 3, ((w32 >> 5) & 0x3F) << 2, (w32 & 0x1F) << 3], -1).astype(np.uint8)
    q = run(np.ascontiguousarray(np.rot90(rgb, 2)))
    g = np.rot90(((w32 >> 5) & 0x3F) << 2, 2).astype(np.int64)
    lap = (g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:] - 4 * g[1:-1, 1:-1]).astype(np.float64)
    sharp = float((lap ** 2).mean() - lap.mean() ** 2)
    gf = g.astype(np.float64); mean = float(gf.mean())
    contrast = math.sqrt(max(float((gf ** 2).mean()) - mean ** 2, 0.0))
    quality = 0.6 * min(sharp / 5, 100) + 0.4 * min(contrast, 100)
    p = (q + 128) / 256.0
    gate = 1 if q >= GATE_Q else 0
    event = (1.0 - p) * 100.0
    cost = min(int(lens[n]) / 8192 * 100, 100)
    svs = 0.0 if gate else 100.0
    act = 'DISCARD' if gate else 'TRANSMIT'
    R.append(dict(n=n, name='s%05d.jpg' % n, len=int(lens[n]), f=float(f[n]), q=q, gate=gate,
                  quality=quality, event=event, cost=cost, svs=svs, act=act))
qs = np.array([r['q'] for r in R]); gs = np.array([r['gate'] for r in R]).astype(bool)
print('R: CONTROL AUC val int8 placa B s2: %.4f (esperado 0.9233)' % roc_auc_score(y, (qs + 128) / 256.0))
print('R: CONTROL compuerta q>=%d en val: nubladas descartadas %d de %d, despejadas descartadas %d de %d (esperado 83/115 y 21/420)' % (
    GATE_Q, (gs & y).sum(), y.sum(), (gs & ~y).sum(), (~y).sum()))
tot = sum(r['len'] for r in R); sav = sum(r['len'] for r in R if r['gate'])
print('R: REGLA B en val: descarta %d de %d frames (%.1f%%); bytes de JPEG %d, descartados %d (%.1f%%), transmitidos %d (%.1f%%)' % (
    gs.sum(), N, 100 * gs.mean(), tot, sav, 100 * sav / tot, tot - sav, 100 * (tot - sav) / tot))

def spread(rs, k):
    if len(rs) <= k: return list(rs)
    return [rs[i] for i in np.linspace(0, len(rs) - 1, k).round().astype(int)]
ok = [r for r in R if r['len'] <= 7500]
G = sorted([r for r in ok if r['gate']], key=lambda r: (r['q'], r['n']))
Ns = sorted([r for r in ok if not r['gate']], key=lambda r: (r['q'], r['n']))
pick = sorted(G[:3] + Ns[-3:] + spread(G[3:], 7) + spread(Ns[:-3], 8), key=lambda r: (r['q'], r['n']))
rows = []
for k2, r in enumerate(pick):
    t = 't%03d' % k2
    shutil.copyfile(JPG + '/' + r['name'], SD + '/' + t + '.jpg'); rows.append((t, r))
path = D + '/pred_cloud_v5_antes_de_flashear.csv'
with open(path, 'w') as fo:
    fo.write('t,val_idx,jpeg,len,f_true,q,gate,quality,event,cost,svs,act\n')
    for t, r in rows:
        fo.write('%s,%d,%s,%d,%.4f,%d,%d,%.4f,%.4f,%.4f,%.4f,%s\n' % (t, r['n'], r['name'], r['len'], r['f'], r['q'], r['gate'], r['quality'], r['event'], r['cost'], r['svs'], r['act']))
print('\nR: LOTE DE %d imagenes (compuerta %d, transmite %d), por q:' % (len(rows), sum(r['gate'] for _, r in rows), sum(1 - r['gate'] for _, r in rows)))
print('R:   t     val   len  f_true    q  gate  quality  event   cost    svs  accion')
for t, r in rows:
    print('R:   %s %5d %5d  %.3f  %4d   %d   %7.3f %6.2f %6.2f %6.2f  %s' % (t, r['n'], r['len'], r['f'], r['q'], r['gate'], r['quality'], r['event'], r['cost'], r['svs'], r['act']))
d20 = [r for _, r in rows[:20]]
dis = [r for r in d20 if r['gate']]; tra = [r for r in d20 if not r['gate']]
summ = 'SUMMARY: 20 frames (discarded=%d compressed=0 transmitted=%d) bytes_transmitted=%d bytes_saved=%d' % (
    len(dis), len(tra), sum(r['len'] for r in tra), sum(r['len'] for r in dis))
open(D + '/pred_cloud_v5_summary.txt', 'w').write(summ + '\n')
print('R: ' + summ)
print('R: SHA-256 %s %s' % (path.split('/')[-1], hashlib.sha256(open(path, 'rb').read()).hexdigest()))
