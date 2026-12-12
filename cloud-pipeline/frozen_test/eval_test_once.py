import os, sys, csv, hashlib
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
import numpy as np, tensorflow as tf
from sklearn.metrics import roc_auc_score
H = os.path.expanduser('~'); S = H + '/vffe-sdtest'; D = S + '/cloud64'
DONE = S + '/test_eval_DONE.txt'
if os.path.exists(DONE): sys.exit('YA SE EVALUO TEST (ver %s). No se repite.' % DONE)
def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()
if not sha(S + '/frozen_test_protocol.txt').startswith('f1155e94'): sys.exit('ABORTO: el protocolo congelado cambio')
for s, e in enumerate(('455b6194ddd4', '616cd907aa23', '9111fa888fd7')):
    if not sha(D + '/cloud_B_s%d_int8.tflite' % s).startswith(e): sys.exit('ABORTO: modelo %d distinto del congelado' % s)
OUT = []
def say(t):
    OUT.append(t); print('R: ' + t, flush=True)

def load(split):
    b = np.load('%s/board_%s.npz' % (D, split)); w = b['W'].astype(np.int32)
    rgb = np.stack([((w >> 11) & 0x1F) << 3, ((w >> 5) & 0x3F) << 2, (w & 0x1F) << 3], -1)[:, ::-1, ::-1]
    return (rgb.astype(np.int16) - 128).astype(np.int8), b['F'][:, 0] + b['F'][:, 1]

def qs(s, Q):
    it = tf.lite.Interpreter(model_path='%s/cloud_B_s%d_int8.tflite' % (D, s),
        experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
    it.allocate_tensors(); i0 = it.get_input_details()[0]; o0 = it.get_output_details()[0]
    out = np.zeros(len(Q), np.int32)
    for i in range(len(Q)):
        it.set_tensor(i0['index'], Q[i:i + 1]); it.invoke(); out[i] = int(it.get_tensor(o0['index'])[0][0])
    return out

Qv, fv = load('val'); yv = fv >= 0.7; thr = {}; auc_v = {}
for s in range(3):
    q = qs(s, Qv); auc_v[s] = roc_auc_score(yv, (q + 128) / 256.0)
    thr[s] = next(t for t in range(-128, 129) if ((q >= t) & ~yv).sum() / (~yv).sum() <= 0.05)
say('umbrales fijados en val (menor q con FPR<=0.05): %s | AUC val int8: %s' % (thr, {k: round(float(v), 4) for k, v in auc_v.items()}))
if thr[2] != 48: sys.exit('ABORTO: el umbral de la semilla 2 en val no es 48; no se toca test')

meta = list(csv.DictReader(open(H + '/vffe-cloud/test/metadata.csv')))
Qt, ft = load('test'); yt = ft >= 0.7
if not (len(meta) == len(ft) == 975): sys.exit('ABORTO: tamanos de test no coinciden')
grp = ('cloud-free', 'almost-clear', 'low-cloudy', 'mid-cloudy', 'cloudy')
gm = [float(ft[[i for i, m in enumerate(meta) if m['cloud_coverage'] == g]].mean()) for g in grp]
say('alineacion test: f media por grupo del CSV %s' % [round(x, 2) for x in gm])
if not all(gm[i] < gm[i + 1] for i in range(4)): sys.exit('ABORTO: el CSV de test no esta alineado con las miniaturas')
say('test: n=%d positivos %d negativos %d prevalencia %.3f' % (len(yt), yt.sum(), (~yt).sum(), yt.mean()))

res = {}
for s in range(3):
    qt = qs(s, Qt); pred = qt >= thr[s]
    tp, fp = int((pred & yt).sum()), int((pred & ~yt).sum()); fn, tn = int((~pred & yt).sum()), int((~pred & ~yt).sum())
    res[s] = dict(auc=roc_auc_score(yt, (qt + 128) / 256.0), rec=tp / (tp + fn), fpr=fp / (fp + tn), qt=qt)
    say('TEST semilla %d (q>=%d): AUC %.4f | recall %.3f (%d/%d) | FPR %.3f (%d/%d) | descarta %.1f%% de los frames' % (
        s, thr[s], res[s]['auc'], res[s]['rec'], tp, tp + fn, res[s]['fpr'], fp, fp + tn, 100 * pred.mean()))
for k in ('auc', 'rec', 'fpr'):
    v = np.array([res[s][k] for s in range(3)]); say('TEST 3 semillas, %s: media %.4f +- %.4f' % (k, v.mean(), v.std(ddof=1)))

roi = np.array([m['roi_id'] for m in meta]); u = np.unique(roi); idx = {r: np.where(roi == r)[0] for r in u}
rng = np.random.default_rng(0); bs = {k: [] for k in ('auc2', 'rec2', 'fpr2', 'aucm')}
for _ in range(1000):
    sel = np.concatenate([idx[r] for r in rng.choice(u, len(u))]); y = yt[sel]
    if y.all() or (~y).all(): continue
    q2 = res[2]['qt'][sel]; pr = q2 >= thr[2]
    bs['auc2'].append(roc_auc_score(y, (q2 + 128) / 256.0)); bs['rec2'].append(pr[y].mean()); bs['fpr2'].append(pr[~y].mean())
    bs['aucm'].append(np.mean([roc_auc_score(y, (res[k]['qt'][sel] + 128) / 256.0) for k in range(3)]))
for k, n in (('auc2', 'semilla 2 AUC'), ('rec2', 'semilla 2 recall'), ('fpr2', 'semilla 2 FPR'), ('aucm', 'AUC media de 3 semillas')):
    say('bootstrap por ROI, %s: IC95%% [%.3f, %.3f]' % (n, np.percentile(bs[k], 2.5), np.percentile(bs[k], 97.5)))

am = float(np.mean([res[s]['auc'] for s in range(3)])); a2 = res[2]['auc']
P1 = 0.87 <= a2 <= 0.93 and 0.87 <= am <= 0.92
P2 = 0.02 <= res[2]['fpr'] <= 0.09 and 0.50 <= res[2]['rec'] <= 0.80
P3 = am < float(np.mean(list(auc_v.values())))
say('PREDICCIONES: P1 %s | P2 %s | P3 %s' % tuple('se cumple' if x else 'FALLA' for x in (P1, P2, P3)))
open(DONE, 'w').write('\n'.join(OUT) + '\n')
say('escrito %s sha256 %s' % (DONE, sha(DONE)))
