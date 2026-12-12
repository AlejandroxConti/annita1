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

Xi_tr, ftr = ideal('train'); Xi_va, fva = ideal('val'); Xb_va, fva2 = board('val')
assert np.allclose(fva, fva2)
PB = np.load(D + '/exp_bp_preds.npz')

def build():
    inp = tf.keras.Input((64, 64, 3)); x = inp
    for k in (8, 16, 32, 32):
        x = tf.keras.layers.Conv2D(k, 3, strides=2, padding='same', activation='relu')(x)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dense(16, activation='relu')(x)
    return tf.keras.Model(inp, tf.keras.layers.Dense(1, activation='sigmoid')(x))

def flip(x, t):
    return tf.image.random_flip_up_down(tf.image.random_flip_left_right(x)), t

rows, pI, pP = [], {}, {}
for seed in (0, 1, 2):
    tf.keras.utils.set_random_seed(seed)
    m = build()
    m.compile(optimizer=tf.keras.optimizers.Adam(1e-3), loss='binary_crossentropy')
    ds = tf.data.Dataset.from_tensor_slices((Xi_tr, ftr)).shuffle(len(ftr), seed=seed).map(flip).batch(64).prefetch(1)
    dv = tf.data.Dataset.from_tensor_slices((Xi_va, fva)).batch(128)
    h = m.fit(ds, validation_data=dv, epochs=80, verbose=0, callbacks=[
        tf.keras.callbacks.EarlyStopping(monitor='val_loss', patience=8, restore_best_weights=True)])
    pI[seed] = m.predict(dv, verbose=0).ravel(); pP[seed] = m.predict(Xb_va, batch_size=128, verbose=0).ravel()
    m.save('%s/cnnA0_s%d.keras' % (D, seed))
    r = dict(ep=int(np.argmin(h.history['val_loss'])) + 1, loss=min(h.history['val_loss']),
             auc7_ideal=roc_auc_score(fva >= 0.7, pI[seed]), auc7_placa=roc_auc_score(fva >= 0.7, pP[seed]))
    rows.append(r); print('A0', seed, {k: round(float(v), 4) for k, v in r.items()}, flush=True)

print('\nA0: media +- desvio (3 semillas)')
for k in ('loss', 'auc7_ideal', 'auc7_placa'):
    v = np.array([r[k] for r in rows]); print('  %s %.4f+-%.4f' % (k, v.mean(), v.std(ddof=1)))
print('  AUC(ideal) - AUC(placa) medio = %+.4f' % np.mean([r['auc7_ideal'] - r['auc7_placa'] for r in rows]))
print('  B (exp_bp) AUC placa medio    = %.4f' % np.mean([roc_auc_score(fva >= 0.7, PB['B_%d' % j]) for j in range(3)]))

roi = np.array([m['roi_id'] for m in csv.DictReader(open('/home/ale/vffe-cloud/val/metadata.csv'))])
u = np.unique(roi); idx = {r: np.where(roi == r)[0] for r in u}
rng = np.random.default_rng(0); gap = {0.7: [], 0.5: []}; dif = {0.7: [], 0.5: []}
for _ in range(2000):
    s = np.concatenate([idx[r] for r in rng.choice(u, len(u))])
    for T in (0.7, 0.5):
        y = fva[s] >= T
        if y.all() or (~y).all(): continue
        ai = np.mean([roc_auc_score(y, pI[j][s]) for j in range(3)])
        ap = np.mean([roc_auc_score(y, pP[j][s]) for j in range(3)])
        ab = np.mean([roc_auc_score(y, PB['B_%d' % j][s]) for j in range(3)])
        gap[T].append(ai - ap); dif[T].append(ab - ap)
for nombre, res in (('A0: AUC(ideal) - AUC(placa), brecha de despliegue', gap), ('B - A0, AUC por el camino de la placa', dif)):
    print('\n' + nombre + ' | bootstrap por ROI (mediana, IC95%)')
    for T, v in res.items():
        v = np.array(v); print('  T=%.1f  %+.4f [%+.4f, %+.4f]  P(>0)=%.3f  n=%d' % (T, np.median(v), np.percentile(v, 2.5), np.percentile(v, 97.5), np.mean(v > 0), len(v)))
np.savez('%s/exp_a0_preds.npz' % D, **{'ideal_%d' % j: pI[j] for j in range(3)}, **{'placa_%d' % j: pP[j] for j in range(3)})
print('sha256 preds:', hashlib.sha256(open('%s/exp_a0_preds.npz' % D, 'rb').read()).hexdigest())
