# Regenera las miniaturas 64x64 de CloudSEN12-high (mismo codigo que se corrio en la terminal).
# uso: python mk_thumbs.py CARPETA_SALIDA val,test,train [rgb|b10]
import os, sys, time
import numpy as np
from PIL import Image
base = os.environ.get('VFFE_CLOUD', os.path.expanduser('~/vffe-cloud'))
N = {'val': 535, 'test': 975, 'train': 8490}
out = os.path.expanduser(sys.argv[1]); os.makedirs(out, exist_ok=True)
splits = sys.argv[2].split(','); kind = sys.argv[3] if len(sys.argv) > 3 else 'rgb'

def thumb(a):
    return np.asarray(Image.fromarray(a).resize((64, 64), Image.Resampling.BOX))

for s in splits:
    n = N[s]; t0 = time.time()
    if kind == 'b10':
        a = np.memmap(f'{base}/{s}/L1C_B10.dat', dtype='int16', mode='r', shape=(n,512,512))
        X = np.zeros((n, 64, 64), np.uint16)
        for i in range(n):
            X[i] = np.clip(np.rint(thumb(np.asarray(a[i, 1:510, 1:510], dtype=np.float32))), 0, 65535)
        np.savez(f'{out}/b10_{s}.npz', X=X)
        print(s, X.shape, 'B10 media', round(float(X.mean()), 1), flush=True)
        continue
    bands = [np.memmap(f'{base}/{s}/L1C_{b}.dat', dtype='int16', mode='r', shape=(n,512,512)) for b in ('B4','B3','B2')]
    y = np.memmap(f'{base}/{s}/LABEL_manual_hq.dat', dtype='int8', mode='r', shape=(n,512,512))
    X = np.zeros((n,64,64,3), np.uint16); F = np.zeros((n,3), np.float32)
    for i in range(n):
        for c in range(3):
            X[i,:,:,c] = np.clip(np.rint(thumb(np.asarray(bands[c][i,1:510,1:510], dtype=np.float32))), 0, 65535)
        yy = np.asarray(y[i,1:510,1:510])
        F[i] = [(yy==1).mean(), (yy==2).mean(), (yy==3).mean()]
    np.savez(f'{out}/{s}.npz', X=X, F=F)
    print(s, X.shape, 'f(1+2) media', round(float((F[:,0]+F[:,1]).mean()),4), f'{time.time()-t0:.0f}s', flush=True)
