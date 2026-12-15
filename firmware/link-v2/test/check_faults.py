# uso: python check_faults.py ESPERADO.txt LOG_REFERENCIA LOG_CAMPANA [BYTES_DE_ARRANQUE]
# ESPERADO.txt es la salida de test/fault_expect. Compara contadores del M4/M7 y el contenido de las tramas entregadas.
import re, sys
exp, delivered = {}, []
for l in open(sys.argv[1]):
    p = l.split()
    if not p: continue
    if p[0] == 'EXPECT': exp[p[1]] = int(p[2])
    elif p[0] == 'DELIVERED': delivered = [int(x) for x in p[1:]]
def frames(path):
    fr, cur, hb, hb2 = [], None, {}, {}
    for l in open(path, errors='replace'):
        m = re.search(r'JPEG frame received: (\d+)', l)
        if m: cur = {'len': int(m[1])}; fr.append(cur); continue
        m = re.search(r'cloud_estimate=([0-9.]+)', l)
        if m and cur is not None and 'p' not in cur: cur['p'] = m[1]
        m = re.search(r'-> (DISCARD|PROCESS/TRANSMIT|COMPRESS)\s*$', l)
        if m and 'SVS OK' in l and cur is not None: cur['a'] = m[1]
        if 'HB:' in l:
            m4 = re.search(r'm4\[([^\]]*)\]', l); m7 = re.search(r'm7\[([^\]]*)\]', l)
            hb = {'m4_' + k: int(v) for k, v in re.findall(r'(\w+)=(\d+)', m4[1])}
            hb.update({'m7_' + k: int(v) for k, v in re.findall(r'(\w+)=(\d+)', m7[1])})
        if 'HB2:' in l: hb2 = {k: int(v) for k, v in re.findall(r'(\w+)=(\d+)', l.split('HB2:')[1])}
    return fr, hb, hb2
ref, _, _ = frames(sys.argv[2]); got, hb, hb2 = frames(sys.argv[3])
bad = 0
def chk(name, ok, detail):
    global bad
    print('%-34s %s  %s' % (name, 'OK ' if ok else 'FALLA', detail)); bad += (not ok)
for k in ('badcs', 'badlen'): chk('M4 ' + k, hb.get('m4_' + k) == exp[k], 'placa %s, esperado %d' % (hb.get('m4_' + k), exp[k]))
for k in ('badhdr', 'badver', 'badtype', 'timeout', 'seqgap', 'seqdup', 'seqreset'):
    chk('enlace ' + k, hb2.get(k) == exp[k], 'placa %s, esperado %d' % (hb2.get(k), exp[k]))
chk('tramas publicadas por el M4', hb.get('m4_seq') == exp['frames_ok'], 'placa %s, esperado %d' % (hb.get('m4_seq'), exp['frames_ok']))
chk('tramas procesadas por el M7', hb.get('m7_ok') == exp['frames_ok'], 'placa %s, esperado %d' % (hb.get('m7_ok'), exp['frames_ok']))
boot = int(sys.argv[4]) if len(sys.argv) > 4 else 0   # bytes received at start-up that are not frames
d = exp['rx'] + boot - hb.get('m4_rx', -10**9)
chk('bytes recibidos (rx)', 0 <= d <= 16, 'placa %s, esperado %d (%d de bytes de arranque; el M4 publica rx con los eventos, los ultimos bytes pueden faltar)' % (hb.get('m4_rx'), exp['rx'] + boot, boot))
for k in ('m4_or', 'm4_fe', 'm4_resync', 'm7_skipped', 'm7_torn', 'm7_busy', 'm7_badlen'): chk('contador ' + k + ' en cero', hb.get(k) == 0, 'placa %s' % hb.get(k))
same = len(got) == len(delivered) and all((g.get('p'), g['len'], g.get('a')) == (ref[i].get('p'), ref[i]['len'], ref[i].get('a')) for g, i in zip(got, delivered))
chk('contenido de las tramas entregadas', same, '%d tramas en la placa, %d esperadas; q, largo y accion contra la referencia' % (len(got), len(delivered)))
print('maxgap_us =', hb2.get('maxgap_us'), '| lastseq =', hb2.get('lastseq'))
print('RESULTADO:', 'TODO COINCIDE' if not bad else 'HAY %d FALLAS' % bad)
