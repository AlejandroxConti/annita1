# Contact-window simulation: which frames reach the ground when downlink time is scarce.
# uso: python contact_window_sim.py LOG_PLACA VAL_NPZ BOARD_VAL_NPZ
# LOG_PLACA: board log of the 535 validation frames (cloud_estimate per frame), VAL_NPZ: F (true fractions),
# BOARD_VAL_NPZ: L (JPEG sizes). Frames are drawn at random from these 535 for every orbit.
import re, sys
import numpy as np
log, valf, boardf = sys.argv[1:4]
p = np.array([float(m.group(1)) for m in (re.search(r'TinyML OK: cloud_estimate=([0-9.]+)', l) for l in open(log, errors='replace')) if m])
F = np.load(valf)['F']; f = F[:, 0] + F[:, 1]; size = np.load(boardf)['L'].astype(float) + 11
assert len(p) == len(f) == len(size), (len(p), len(f), len(size))
N = len(p); GATE = 0.6875; ORBIT = 95 * 60; CADENCE = 10; PER = ORBIT // CADENCE; WARM = 3; NORB = 40

def run(policy, rate, store, pass_every, window=8 * 60, seed=7):
    rng = np.random.default_rng(seed); q = []; used = 0.0; got = []; lost = []
    for o in range(NORB):
        idx = rng.integers(0, N, PER); delivered = []; dropped_clear = 0.0
        for k, i in enumerate(idx):
            if policy in ('filtro+orden', 'filtro+valor') and p[i] >= GATE:
                continue                                   # the cloud gate discards it
            q.append(i); used += size[i]
            val = (1 - f[i]) if policy == 'oraculo' else (1 - p[i])
            while used > store:         # storage full: drop oldest (FIFO) or least valuable
                if policy in ('todo+orden', 'filtro+orden'): j = q.pop(0)
                else: j = min(q, key=lambda j: (1 - f[j]) if policy == 'oraculo' else (1 - p[j])); q.remove(j)
                used -= size[j]; dropped_clear += 1 - f[j]
        if o % pass_every == pass_every - 1:               # contact window at the end of the orbit
            budget = rate * window
            order = list(q) if policy in ('todo+orden', 'filtro+orden') else sorted(q, key=lambda j: -((1 - f[j]) if policy == 'oraculo' else (1 - p[j])))
            for j in order:
                if size[j] <= budget:
                    budget -= size[j]; delivered.append(j); q.remove(j); used -= size[j]
        if o >= WARM:
            got.append((len(delivered), sum(1 - f[j] for j in delivered), sum(f[j] >= 0.7 for j in delivered), sum(size[j] for j in delivered if f[j] >= 0.7), sum(size[j] for j in delivered)))
            lost.append(dropped_clear)
    a = np.array(got).mean(0)
    return a[0], a[1], (100 * a[3] / a[4] if a[4] else 0.0), float(np.mean(lost))

gen_clear = float(np.mean([(1 - f[np.random.default_rng(s).integers(0, N, PER)]).sum() for s in range(20)]))
print('por orbita se generan %d imagenes (%.0f KB) con %.0f de "area despejada"; el filtro descarta %.1f %% de la muestra' % (PER, PER * size.mean() / 1000, gen_clear, 100 * (p >= GATE).mean()))
print('%-34s %-14s | %9s %12s %14s %12s' % ('escenario', 'politica', 'imagenes', 'area despej.', 'bytes nube %', 'despej.perd.'))
for rate, store, pe in ((1200, 2e6, 1), (4800, 2e6, 1), (1200, 8e6, 1), (1200, 8e6, 3)):
    for pol in ('todo+orden', 'filtro+orden', 'filtro+valor', 'todo+valor', 'oraculo'):
        n, area, cl, lo = run(pol, rate, store, pe)
        print('%-34s %-14s | %9.0f %12.0f %14.1f %12.0f' % ('%.1f kbps, %d MB, 1 pase c/%d orb' % (rate * 8 / 1000, store / 1e6, pe), pol, n, area, cl, lo))
