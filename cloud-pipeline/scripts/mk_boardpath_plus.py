import os, sys, subprocess
import numpy as np
from PIL import Image
H = os.path.expanduser('~'); S = H + '/vffe-sdtest'; D = H + '/vffe-cloud12p'; TJ = S + '/tj_dump_bin'

def rgb_of(W):
    w = W.astype(np.int32)
    return np.stack([((w >> 11) & 0x1F) << 3, ((w >> 5) & 0x3F) << 2, (w & 0x1F) << 3], -1).astype(np.uint8)

for split in ('val', 'train'):
    d = np.load(D + '/%s.npz' % split); X16 = d['X']; F = d['F']; N = len(X16)
    X8 = np.rint(np.clip(X16.astype(np.float32), 0, 10000) / 10000 * 255).astype(np.uint8)
    jd = D + '/bp_%s_jpg' % split; rd = D + '/bp_%s_565' % split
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

