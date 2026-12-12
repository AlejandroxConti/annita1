import os, sys, subprocess
import numpy as np
from PIL import Image
H = os.path.expanduser('~'); S = H + '/vffe-sdtest'; D = S + '/cloud64'; TJ = S + '/tj_dump_bin'

def rgb_of(W):
    w = W.astype(np.int32)
    return np.stack([((w >> 11) & 0x1F) << 3, ((w >> 5) & 0x3F) << 2, (w & 0x1F) << 3], -1).astype(np.uint8)

for split in ('val', 'train'):
    d = np.load(D + '/%s.npz' % split); X16 = d['X']; F = d['F']; N = len(X16)
    X8 = np.rint(np.clip(X16.astype(np.float32), 0, 10000) / 10000 * 255).astype(np.uint8)
    jd = S + '/bp_%s_jpg' % split; rd = S + '/bp_%s_565' % split
    os.makedirs(jd, exist_ok=True); os.makedirs(rd, exist_ok=True)
    names = ['s%05d.jpg' % i for i in range(N)]
    for i, n in enumerate(names):
        Image.fromarray(X8[i]).save(jd + '/' + n, quality=90)
    lens = np.array([os.path.getsize(jd + '/' + n) for n in names])
    good = 0
    for a in range(0, N, 500):
        out = subprocess.run([TJ, rd] + [jd + '/' + n for n in names[a:a + 500]], capture_output=True, text=True)
        good += sum(('prepare=0' in l and 'decomp=0' in l and ' 64x64 ' in l) for l in out.stdout.splitlines() if 'prepare=' in l)
    print(split, N, 'decodificadas bien:', good, '| JPEG min/media/max bytes:', int(lens.min()), int(lens.mean()), int(lens.max()), '| mayores de 8000 B:', int((lens > 8000).sum()))
    if good != N: sys.exit('ABORTO: alguna imagen no decodifico')
    W = np.stack([np.fromfile(rd + '/' + n + '.rgb565', dtype='<u2').reshape(64, 64) for n in names])
    np.savez(D + '/board_%s.npz' % split, W=W, F=F, L=lens)
    print('guardado', D + '/board_%s.npz' % split, W.shape)

# control de punta a punta: el modelo int8 de la semilla 0 sobre val por el camino de la placa
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
import tensorflow as tf
from sklearn.metrics import roc_auc_score
b = np.load(D + '/board_val.npz'); R = rgb_of(b['W'])[:, ::-1, ::-1]; f = b['F'][:, 0] + b['F'][:, 1]
it = tf.lite.Interpreter(model_path=D + '/cloud_rgb_int8.tflite',
    experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
it.allocate_tensors(); i0 = it.get_input_details()[0]; o0 = it.get_output_details()[0]
q = np.zeros(len(R))
for i in range(len(R)):
    it.set_tensor(i0['index'], (R[i].astype(np.int16) - 128).astype(np.int8)[None]); it.invoke()
    q[i] = int(it.get_tensor(o0['index'])[0][0])
print('CONTROL: AUC val por el camino de la placa, modelo int8 semilla 0: %.4f (esperado 0.8944)' % roc_auc_score(f >= 0.7, (q + 128) / 256))
