import os, hashlib
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
import numpy as np, tensorflow as tf
from collections import Counter
from sklearn.metrics import roc_auc_score
D = '/home/ale/vffe-sdtest/cloud64'

def board(s):
    b = np.load('%s/board_%s.npz' % (D, s)); w = b['W'].astype(np.int32)
    rgb = np.stack([((w >> 11) & 0x1F) << 3, ((w >> 5) & 0x3F) << 2, (w & 0x1F) << 3], -1)[:, ::-1, ::-1]
    return rgb.astype(np.float32) / 255.0, b['F'][:, 0] + b['F'][:, 1]

Xtr, ftr = board('train'); Xva, fva = board('val')
cal = np.random.default_rng(0).choice(len(Xtr), 500, replace=False)
y = fva >= 0.7
Qin = (np.rint(Xva * 255).astype(np.int16) - 128).astype(np.int8)
for seed in (0, 1, 2):
    model = tf.keras.models.load_model('%s/cnnB_s%d.keras' % (D, seed))
    model.export('%s/cnnB_s%d_sm' % (D, seed))
    def rep():
        yield [np.zeros((1, 64, 64, 3), np.float32)]
        yield [np.ones((1, 64, 64, 3), np.float32)]
        for i in cal:
            yield [Xtr[i:i + 1]]
    conv = tf.lite.TFLiteConverter.from_saved_model('%s/cnnB_s%d_sm' % (D, seed))
    conv.optimizations = [tf.lite.Optimize.DEFAULT]
    conv.representative_dataset = rep
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    conv.inference_input_type = tf.int8
    conv.inference_output_type = tf.int8
    tfl = conv.convert()
    path = '%s/cloud_B_s%d_int8.tflite' % (D, seed)
    open(path, 'wb').write(tfl)
    it = tf.lite.Interpreter(model_content=tfl,
        experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
    it.allocate_tensors()
    i0 = it.get_input_details()[0]; o0 = it.get_output_details()[0]
    sc, zp = i0['quantization']; so, zo = o0['quantization']
    ok_in = abs(sc - 1 / 255) < 1e-6 and zp == -128
    pq = np.zeros(len(Xva), np.float32)
    for i in range(len(Xva)):
        it.set_tensor(i0['index'], Qin[i:i + 1]); it.invoke()
        pq[i] = (float(it.get_tensor(o0['index'])[0, 0]) - zo) * so
    pf = model.predict(Xva, batch_size=128, verbose=0).ravel()
    print('B semilla %d: %d B, sha256 %s' % (seed, len(tfl), hashlib.sha256(tfl).hexdigest()))
    print('  entrada', (sc, zp), 'OK 1/255 y -128:', ok_in, '| salida', (so, zo), '| ops', dict(Counter(d['op_name'] for d in it._get_ops_details())))
    print('  AUC placa float %.4f  int8 %.4f | |dp| medio %.4f max %.4f | misma decision p>=0.7: %.4f' % (
        roc_auc_score(y, pf), roc_auc_score(y, pq), np.abs(pf - pq).mean(), np.abs(pf - pq).max(), ((pf >= 0.7) == (pq >= 0.7)).mean()), flush=True)
