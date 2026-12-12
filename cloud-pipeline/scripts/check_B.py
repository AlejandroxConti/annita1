import os, hashlib
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
import numpy as np, tensorflow as tf
from sklearn.metrics import roc_auc_score
D = '/home/ale/vffe-sdtest/cloud64'
b = np.load(D + '/board_val.npz'); w = b['W'].astype(np.int32)
rgb = np.stack([((w >> 11) & 0x1F) << 3, ((w >> 5) & 0x3F) << 2, (w & 0x1F) << 3], -1)[:, ::-1, ::-1]
Qin = (rgb.astype(np.int16) - 128).astype(np.int8)
y = (b['F'][:, 0] + b['F'][:, 1]) >= 0.7
PB = np.load(D + '/exp_bp_preds.npz')
casos = [('ANTERIOR (semilla 0, entrada ideal)', D + '/cloud_rgb_int8.tflite', None)]
casos += [('B semilla %d' % s, D + '/cloud_B_s%d_int8.tflite' % s, PB['B_%d' % s]) for s in range(3)]
for name, path, pf in casos:
    raw = open(path, 'rb').read()
    it = tf.lite.Interpreter(model_content=raw,
        experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
    it.allocate_tensors()
    i0 = it.get_input_details()[0]; o0 = it.get_output_details()[0]
    ops = [d['op_name'] for d in it._get_ops_details()]
    print('R: %s | %d B | sha256 %s' % (name, len(raw), hashlib.sha256(raw).hexdigest()))
    print('R:   entrada %s | salida %s | tensores %d | ops en orden: %s' % (i0['quantization'], o0['quantization'], len(it.get_tensor_details()), ops))
    if pf is not None:
        sc, zp = i0['quantization']; so, zo = o0['quantization']
        pq = np.zeros(len(Qin), np.float32)
        for i in range(len(Qin)):
            it.set_tensor(i0['index'], Qin[i:i + 1]); it.invoke()
            pq[i] = (float(it.get_tensor(o0['index'])[0, 0]) - zo) * so
        print('R:   AUC placa float %.4f int8 %.4f | |dp| medio %.4f max %.4f | misma decision p>=0.7: %.4f' % (
            roc_auc_score(y, pf), roc_auc_score(y, pq), np.abs(pf - pq).mean(), np.abs(pf - pq).max(), ((pf >= 0.7) == (pq >= 0.7)).mean()))
