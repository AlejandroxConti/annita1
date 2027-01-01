# Figura de ejemplos de validacion para el README. Completa __YEARS__ con los anios de las imagenes usadas.
import os
import numpy as np, tensorflow as tf
from PIL import Image, ImageDraw
D = os.path.expanduser('~/vffe-cloud12p')
b = np.load(D + '/board_val.npz'); v = np.load(D + '/val.npz'); w = b['W'].astype(np.int32)
rgb = np.stack([((w >> 11) & 0x1F) << 3, ((w >> 5) & 0x3F) << 2, (w & 0x1F) << 3], -1)[:, ::-1, ::-1]
X = (rgb.astype(np.int16) - 128).astype(np.int8)
f = b['F'][:, 0] + b['F'][:, 1]; y = f >= 0.7
it = tf.lite.Interpreter(model_path=D + '/cloud_B_s2_int8.tflite',
    experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
it.allocate_tensors(); i = it.get_input_details()[0]['index']; o = it.get_output_details()[0]['index']
q = np.zeros(len(X), int)
for n in range(len(X)):
    it.set_tensor(i, X[n:n + 1]); it.invoke(); q[n] = int(it.get_tensor(o)[0, 0])
d = q >= 52
rows = (('Discarded, cloudy (correct)', d & y), ('Transmitted, not cloudy (correct)', ~d & ~y),
        ('Discarded, not cloudy (error)', d & ~y), ('Transmitted, cloudy (error)', ~d & y))
canvas = Image.new('RGB', (4 * 200, 4 * 236), 'white'); draw = ImageDraw.Draw(canvas); years = set()
for r, (title, mask) in enumerate(rows):
    idx = np.flatnonzero(mask); idx = idx[np.argsort(q[idx], kind='stable')]
    pick = idx[np.linspace(0, len(idx) - 1, 6).round().astype(int)[1:5]]
    draw.text((4, r * 236 + 4), title, fill='black')
    for c, n in enumerate(pick):
        a = np.clip(v['X'][n].astype(np.float32) / 3500 * 255, 0, 255).astype(np.uint8)
        canvas.paste(Image.fromarray(a).resize((192, 192), Image.Resampling.NEAREST), (c * 200 + 4, r * 236 + 20))
        draw.text((c * 200 + 4, r * 236 + 216), 'f=%.2f  q=%d' % (f[n], q[n]), fill='black')
        years.add(str(v['s2_id'][n]).split('_')[2][:4])
canvas.save('figures/examples.png')
t = open('README.md').read().replace('__YEARS__', ', '.join(sorted(years)))
open('README.md', 'w').write(t)
print('anios:', sorted(years), '| por fila:', [int(m.sum()) for _, m in rows])
