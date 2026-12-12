# uso: python cmp_npz.py CARPETA_NUEVA CARPETA_ORIGINAL archivo1.npz archivo2.npz ...
import sys, os
import numpy as np
A, B = (os.path.expanduser(p) for p in sys.argv[1:3]); ok = True
for f in sys.argv[3:]:
    a, b = np.load(f'{A}/{f}'), np.load(f'{B}/{f}')
    for k in b.files:
        same = k in a.files and a[k].shape == b[k].shape and a[k].dtype == b[k].dtype and np.array_equal(a[k], b[k])
        ok &= same; print(f, k, b[k].shape, b[k].dtype, 'IGUAL' if same else 'DISTINTO')
print('RESULTADO:', 'TODO IDENTICO' if ok else 'HAY DIFERENCIAS')
