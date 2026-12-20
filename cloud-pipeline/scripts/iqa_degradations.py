# Response of the board's image-quality score (and of the cloud classifier) to controlled degradations.
# Each degraded image goes through the same path as on the board: JPEG, tj_dump_bin (tjpgd), RGB565.
# uso: python iqa_degradations.py            (needs ~/vffe-sdtest/cloud64/{val,board_val}.npz, tj_dump_bin, cloud_B_s2_int8.tflite)
import os, subprocess, shutil, sys
import numpy as np
from PIL import Image, ImageFilter
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
import tensorflow as tf
from sklearn.metrics import roc_auc_score
from iqa_port import luma_from_rgb565, iqa

H = os.path.expanduser('~'); S = H + '/vffe-sdtest'; D = S + '/cloud64'; TJ = S + '/tj_dump_bin'; T = '/tmp/degr'
d = np.load(D + '/val.npz'); X16 = d['X']; F = d['F']; N = len(X16)
y = (F[:, 0] + F[:, 1]) >= 0.7
X8 = np.rint(np.clip(X16.astype(np.float32), 0, 10000) / 10000 * 255).astype(np.uint8)
Wboard = np.load(D + '/board_val.npz')['W']

def blur(s): return lambda im, i: np.asarray(Image.fromarray(im).filter(ImageFilter.GaussianBlur(radius=s)))
def noise(s):
    def f(im, i):
        r = np.random.default_rng(1000 + i)
        return np.clip(np.rint(im.astype(np.float32) + r.normal(0, s, im.shape)), 0, 255).astype(np.uint8)
    return f
def contrast(k):
    def f(im, i):
        m = im.mean()
        return np.clip(np.rint(m + k * (im.astype(np.float32) - m)), 0, 255).astype(np.uint8)
    return f
conds = [('baseline (jpeg q90)', lambda im, i: im, 90)]
conds += [('blur sigma %.1f' % s, blur(s), 90) for s in (0.5, 1.0, 1.5, 2.0)]
conds += [('ruido gauss s=%d' % s, noise(s), 90) for s in (5, 10, 20)]
conds += [('contraste x%.2f' % k, contrast(k), 90) for k in (0.75, 0.5, 0.25)]
conds += [('jpeg q%d' % q, lambda im, i: im, q) for q in (50, 20)]

def decode(imgs, quality):
    jd = T + '/jpg'; rd = T + '/565'
    shutil.rmtree(T, ignore_errors=True); os.makedirs(jd); os.makedirs(rd)
    names = ['s%05d.jpg' % i for i in range(N)]
    for i, n in enumerate(names): Image.fromarray(imgs[i]).save(jd + '/' + n, quality=quality)
    good = 0
    for a in range(0, N, 500):
        out = subprocess.run([TJ, rd] + [jd + '/' + n for n in names[a:a + 500]], capture_output=True, text=True)
        good += sum(('prepare=0' in l and 'decomp=0' in l and ' 64x64 ' in l) for l in out.stdout.splitlines() if 'prepare=' in l)
    if good != N: sys.exit('ABORTO: %d de %d imagenes decodificadas' % (good, N))
    W = np.stack([np.fromfile(rd + '/' + n + '.rgb565', dtype='<u2').reshape(64, 64) for n in names])
    shutil.rmtree(T, ignore_errors=True)
    return W

it = tf.lite.Interpreter(model_path=D + '/cloud_B_s2_int8.tflite',
    experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
it.allocate_tensors(); i0 = it.get_input_details()[0]; o0 = it.get_output_details()[0]
def classify(W):
    w = W.astype(np.int32)
    R = np.stack([((w >> 11) & 0x1F) << 3, ((w >> 5) & 0x3F) << 2, (w & 0x1F) << 3], -1)[:, ::-1, ::-1]
    Q = (R.astype(np.int16) - 128).astype(np.int8); q = np.zeros(N, np.int32)
    for i in range(N):
        it.set_tensor(i0['index'], Q[i:i + 1]); it.invoke(); q[i] = int(it.get_tensor(o0['index'])[0][0])
    return q

print('%-22s | %9s %9s %9s | %6s %6s %6s' % ('condicion', 'nitidez', 'contraste', 'calidad', 'AUC', 'recall', 'FPR'))
for k, (name, fn, quality) in enumerate(conds):
    W = decode(np.stack([fn(X8[i], i) for i in range(N)]), quality)
    if k == 0: print('(baseline: W igual a board_val.npz en %d de %d imagenes)' % ((W == Wboard).all((1, 2)).sum(), N))
    sh, sd, mn, ql = iqa(luma_from_rgb565(W)); q = classify(W)
    pos = q >= 48
    print('%-22s | %9.1f %9.2f %9.2f | %6.4f %6.3f %6.3f' % (name, np.median(sh), np.median(sd), np.median(ql),
          roc_auc_score(y, (q + 128) / 256), (pos & y).sum() / y.sum(), (pos & ~y).sum() / (~y).sum()))
print('(medianas sobre %d imagenes de val; AUC/recall/FPR del clasificador con q>=48 sobre las mismas imagenes degradadas)' % N)
