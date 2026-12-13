# uso: python cmp_run_logs.py LOG_REFERENCIA LOG_NUEVO
# Compara q, largo y accion frame a frame y resume el ultimo HB / HB2 del log nuevo.
import re, sys
def parse(p):
    fr, cur, hb, hb2, err = [], None, None, None, 0
    for l in open(p, errors='replace'):
        if 'ERROR' in l: err += 1
        m = re.search(r'JPEG frame received: (\d+)', l)
        if m: cur = {'len': int(m[1])}; fr.append(cur); continue
        m = re.search(r'cloud_estimate=([0-9.]+)', l)
        if m and cur is not None and 'p' not in cur: cur['p'] = m[1]
        m = re.search(r'-> (DISCARD|PROCESS/TRANSMIT|COMPRESS)\s*$', l)
        if m and 'SVS OK' in l and cur is not None: cur['a'] = m[1]
        if 'HB:' in l: hb = l.strip()
        if 'HB2:' in l: hb2 = l.strip()
    return fr, hb, hb2, err
A, _, _, eA = parse(sys.argv[1]); B, hb, hb2, eB = parse(sys.argv[2])
dif = [i for i, (a, b) in enumerate(zip(A, B)) if (a.get('p'), a['len'], a.get('a')) != (b.get('p'), b['len'], b.get('a'))]
print('frames: ref %d, nuevo %d; lineas ERROR: ref %d, nuevo %d' % (len(A), len(B), eA, eB))
print('RESULTADO:', 'q, largo y accion IDENTICOS en todos los frames' if not dif and len(A) == len(B) else 'HAY DIFERENCIAS en %d frames: %s' % (len(dif), dif[:10]))
print(hb); print(hb2)
