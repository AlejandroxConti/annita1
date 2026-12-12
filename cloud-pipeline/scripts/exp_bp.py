import os, csv, hashlib
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
import numpy as np, tensorflow as tf
from sklearn.metrics import roc_auc_score
D = '/home/ale/vffe-sdtest/cloud64'

def ideal(s):
    d = np.load('%s/%s.npz' % (D, s))
    X = np.rint(np.clip(d['X'].astype(np.float32), 0, 10000) / 10000 * 255) / 255.0
    return X.astype(np.float32), d['F'][:, 0] + d['F'][:, 1]

def board(s):
    b = np.load('%s/board_%s.npz' % (D, s)); w = b['W'].astype(np.int32)
    rgb = np.stack([((w >> 11) & 0x1F) << 3, ((w >> 5) & 0x3F) << 2, (w & 0x1F) << 3], -1)[:, ::-1, ::-1]
    return rgb.astype(np.float32) / 255.0, b['F'][:, 0] + b['F'][:, 1]

Xi_tr, ftr = ideal('train'); Xi_va, fva = ideal('val')
Xb_tr, ftr2 = board('train'); Xb_va, fva2 = board('val')
assert np.allclose(ftr, ftr2) and np.allclose(fva, fva2)
print('datos: train', Xi_tr.shape, 'val', Xi_va.shape, '| entrada placa: min/max', float(Xb_va.min()), float(Xb_va.max()), flush=True)

def build():
    inp = tf.keras.Input((64, 64, 3)); x = inp
    for k in (8, 16, 32, 32):
        x = tf.keras.layers.Conv2D(k, 3, strides=2, padding='same', activation='relu')(x)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dense(16, activation='relu')(x)
    return tf.keras.Model(inp, tf.keras.layers.Dense(1, activation='sigmoid')(x))

def flip(x, t):
    return tf.image.random_flip_up_down(tf.image.random_flip_left_right(x)), t

rows, preds = {}, {}
for rec, Xtr in (('A', Xi_tr), ('B', Xb_tr)):
    for seed in (0, 1, 2):
        tf.keras.utils.set_random_seed(seed)
        m = build()
        m.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss='binary_crossentropy')
        ds = tf.data.Dataset.from_tensor_slices((Xtr, ftr)).shuffle(len(ftr), seed=seed).map(flip).batch(64).prefetch(1)
        dv = tf.data.Dataset.from_tensor_slices((Xb_va, fva)).batch(128)
        h = m.fit(ds, validation_data=dv, epochs=80, verbose=0, callbacks=[
            tf.keras.callbacks.EarlyStopping(monitor='val_loss', patience=8, restore_best_weights=True)])
        pb = m.predict(dv, verbose=0).ravel(); pi = m.predict(Xi_va, batch_size=128, verbose=0).ravel()
        preds['%s_%d' % (rec, seed)] = pb
        r = dict(ep=int(np.argmin(h.history['val_loss'])) + 1, loss=min(h.history['val_loss']),
                 auc7_placa=roc_auc_score(fva >= 0.7, pb), auc5_placa=roc_auc_score(fva >= 0.5, pb),
                 mae_placa=float(np.abs(pb - fva).mean()), auc7_ideal=roc_auc_score(fva >= 0.7, pi))
        rows.setdefault(rec, []).append(r)
        m.save('%s/cnn%s_s%d.keras' % (D, rec, seed))
        print(rec, seed, {k: round(float(v), 4) for k, v in r.items()}, flush=True)

print('\nmedia +- desvio (3 semillas)')
for rec, rs in rows.items():
    print('%s' % rec, end='  ')
    for k in ('loss', 'auc7_placa', 'auc5_placa', 'mae_placa', 'auc7_ideal'):
        v = np.array([r[k] for r in rs]); print('%s %.4f+-%.4f' % (k, v.mean(), v.std(ddof=1)), end='  ')
    print()
for rec in ('A', 'B'):
    g = np.mean([r['auc7_ideal'] - r['auc7_placa'] for r in rows[rec]])
    print('%s: AUC(ideal) - AUC(placa) medio = %+.4f' % (rec, g))

roi = np.array([m['roi_id'] for m in csv.DictReader(open('/home/ale/vffe-cloud/val/metadata.csv'))])
u = np.unique(roi); idx = {r: np.where(roi == r)[0] for r in u}
rng = np.random.default_rng(0); res = {0.7: [], 0.5: []}
for _ in range(2000):
    s = np.concatenate([idx[r] for r in rng.choice(u, len(u))])
    for T in (0.7, 0.5):
        y = fva[s] >= T
        if y.all() or (~y).all(): continue
        a = np.mean([roc_auc_score(y, preds['A_%d' % j][s]) for j in range(3)])
        b = np.mean([roc_auc_score(y, preds['B_%d' % j][s]) for j in range(3)])
        res[T].append(b - a)
print('\nB - A, AUC por el camino de la placa en val, bootstrap por ROI (mediana, IC95%)')
for T, v in res.items():
    v = np.array(v); print('  T=%.1f  %+.4f [%+.4f, %+.4f]  P(>0)=%.3f  n=%d' % (T, np.median(v), np.percentile(v, 2.5), np.percentile(v, 97.5), np.mean(v > 0), len(v)))
np.savez('%s/exp_bp_preds.npz' % D, **preds)
print('sha256 preds:', hashlib.sha256(open('%s/exp_bp_preds.npz' % D, 'rb').read()).hexdigest())
