# uso: python prof_stats.py LOG_REFERENCIA LOG_PROF
# Compara q, largo y accion frame a frame y resume los tiempos por etapa (ciclos de SysTick -> us).
import re, sys, statistics as st
def parse(p):
    fr, prof, hz, cur = [], [], None, None
    for l in open(p, errors='replace'):
        m = re.search(r'JPEG frame received: (\d+)', l)
        if m: cur = {'len': int(m[1])}; fr.append(cur); continue
        m = re.search(r'cloud_estimate=([0-9.]+)', l)
        if m and cur is not None and 'p' not in cur: cur['p'] = m[1]
        m = re.search(r'-> (DISCARD|PROCESS/TRANSMIT|COMPRESS)\s*$', l)
        if m and 'SVS OK' in l and cur is not None: cur['a'] = m[1]
        m = re.search(r'PROF: hz=(\d+)', l)
        if m: hz = int(m[1])
        m = re.search(r'PROF: dec=(\d+) pxp=(\d+) pxpcb=(\d+) iqa=(\d+) feat=(\d+) mlin=(\d+) mlinv=(\d+)', l)
        if m: prof.append(tuple(int(x) for x in m.groups()))
    return fr, prof, hz
A, _, _ = parse(sys.argv[1]); B, prof, hz = parse(sys.argv[2])
dif = [i for i, (a, b) in enumerate(zip(A, B)) if (a.get('p'), a['len'], a.get('a')) != (b.get('p'), b['len'], b.get('a'))]
print('frames: ref %d, prof %d, lineas PROF %d, reloj %d Hz' % (len(A), len(B), len(prof), hz))
print('RESULTADO:', 'q, largo y accion IDENTICOS en todos los frames' if not dif and len(A) == len(B) == len(prof) else 'HAY DIFERENCIAS: %s' % dif[:10])
names = ['decodificacion', 'PXP total (incluye k_msleep)', 'PXP hardware (callback)', 'IQA', 'caracteristicas', 'TinyML entrada', 'TinyML invoke']
print('%-30s %8s %8s %8s %8s  (us)' % ('etapa', 'min', 'mediana', 'media', 'max'))
cols = list(zip(*prof))
for n, c in zip(names, cols):
    us = [x / hz * 1e6 for x in c]
    print('%-30s %8.1f %8.1f %8.1f %8.1f' % (n, min(us), st.median(us), st.mean(us), max(us)))
hw = [(p[0] + p[2] + p[3] + p[4] + p[5] + p[6]) / hz * 1e6 for p in prof]
print('CPU activa por frame (PXP hardware): mediana %.0f us, max %.0f us' % (st.median(hw), max(hw)))
