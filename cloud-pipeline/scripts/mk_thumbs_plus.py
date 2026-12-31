# Miniaturas 64x64 desde CloudSEN12+ (CC0), leidas en forma remota.
# uso: python mk_thumbs_plus.py CARPETA_SALIDA validation,test,train
import os, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import rasterio
import tacoreader
from PIL import Image

N = {'validation': 535, 'test': 975, 'train': 8490}
NAME = {'validation': 'val', 'test': 'test', 'train': 'train'}
out = os.path.expanduser(sys.argv[1]); os.makedirs(out, exist_ok=True)
ds = tacoreader.load('tacofoundation:cloudsen12-l1c')

def thumb(a):
    return np.asarray(Image.fromarray(a).resize((64, 64), Image.Resampling.BOX))

def one(i):
    for attempt in range(5):
        try:
            s = ds.read(i)
            with rasterio.open(s.read(0)) as src:
                a = src.read([4, 3, 2])[:, :509, :509].astype(np.float32)
            with rasterio.open(s.read(1)) as src:
                y = src.read(1)[:509, :509]
            break
        except Exception as e:
            if attempt == 4:
                raise
            print('reintento', i, e, flush=True)
            time.sleep(5 * (attempt + 1))
    assert y.max() <= 3, f'etiqueta inesperada en {i}'
    x = np.stack([thumb(a[c]) for c in range(3)], axis=-1)
    x = np.clip(np.rint(x), 0, 65535).astype(np.uint16)
    return x, [(y == k).mean() for k in (1, 2, 3)]

for split in sys.argv[2].split(','):
    path = f'{out}/{NAME[split]}.npz'
    if os.path.exists(path):
        sys.exit(f'ya existe {path}, no se pisa')
    mask = ((ds['label_type'] == 'high') & (ds['real_proj_shape'] == 509)
            & (ds['tortilla:data_split'] == split)).to_numpy()
    idx = [int(i) for i in np.flatnonzero(mask)]
    assert len(idx) == N[split], (split, len(idx))
    X = np.zeros((len(idx), 64, 64, 3), np.uint16)
    F = np.zeros((len(idx), 3), np.float32)
    t0 = time.time()
    with ThreadPoolExecutor(8) as pool:
        for n, (x, f) in enumerate(pool.map(one, idx)):
            X[n], F[n] = x, f
            if (n + 1) % 50 == 0:
                print(split, n + 1, f'{time.time() - t0:.0f}s', flush=True)
    meta = ds.iloc[idx]
    np.savez(path, X=X, F=F, s2_id=meta['s2_id'].to_numpy(str),
             roi_id=meta['roi_id'].to_numpy(str))
    print(split, X.shape, 'f(1+2) media', round(float(F[:, :2].sum(1).mean()), 4),
          f'{time.time() - t0:.0f}s', flush=True)
