import os, csv
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
import numpy as np, tensorflow as tf
H = os.path.expanduser('~'); S = H + '/vffe-sdtest'; D = S + '/cloud64'
b = np.load(D + '/board_val.npz'); W = b['W']; N = len(W)
w = W.astype(np.int32)
RGB = np.stack([((w >> 11) & 0x1F) << 3, ((w >> 5) & 0x3F) << 2, (w & 0x1F) << 3], -1)
Q = (RGB[:, ::-1, ::-1].astype(np.int16) - 128).astype(np.int8)
OR = tf.lite.experimental.OpResolverType

def qs(kind):
    it = tf.lite.Interpreter(model_path=D + '/cloud_B_s2_int8.tflite', experimental_op_resolver_type=kind)
    it.allocate_tensors(); i0 = it.get_input_details()[0]; o0 = it.get_output_details()[0]
    out = np.zeros(N, np.int32)
    for i in range(N):
        it.set_tensor(i0['index'], Q[i:i + 1]); it.invoke(); out[i] = int(it.get_tensor(o0['index'])[0][0])
    return out

q_ref = qs(OR.BUILTIN_REF); q_opt = qs(OR.BUILTIN)
d = q_opt - q_ref
print('R: val (%d): q distinto entre BUILTIN_REF y BUILTIN en %d imagenes (%.1f%%); diferencia min/max %d/%d' % (N, (d != 0).sum(), 100 * (d != 0).mean(), d.min(), d.max()))
print('R: decision q>=48 distinta entre ambos en %d imagenes' % ((q_ref >= 48) != (q_opt >= 48)).sum())
obs = {}
for fn in ('pred_cloud_v2_antes_de_flashear.csv', 'pred_cloud_v5_antes_de_flashear.csv'):
    for r in csv.DictReader(open(S + '/' + fn)): obs[int(r['val_idx'])] = int(r['q'])
obs[148] = 50; obs[525] = 84
ids = sorted(obs)
for nombre, qq in (('BUILTIN_REF', q_ref), ('BUILTIN', q_opt)):
    bad = [(i, int(qq[i]), obs[i]) for i in ids if qq[i] != obs[i]]
    print('R: %s reproduce la placa en %d de %d imagenes observadas; no coinciden (val, modelo PC, placa): %s' % (nombre, len(ids) - len(bad), len(ids), bad))
for i in (148, 525):
    print('R: val %d: q placa %d | REF %d | OPT %d | R,G,B medios de 8 bits en la PC %s' % (i, obs[i], q_ref[i], q_opt[i], [int(RGB[i][..., c].mean()) for c in range(3)]))
