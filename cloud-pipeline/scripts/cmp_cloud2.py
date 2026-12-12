import re, sys, csv
log = open(sys.argv[1], 'rb').read().decode('utf-8', 'replace')
exp = list(csv.DictReader(open(sys.argv[2])))
summ = open(sys.argv[3]).read().strip() if len(sys.argv) > 3 else None
AC = {'DISCARD': 'DISCARDED', 'COMPRESS': 'ADDITIONAL COMPRESSION', 'TRANSMIT': 'TRANSMIT TO GROUND STATION'}
fr = []; got_summ = None
for line in log.splitlines():
    m = re.search(r'JPEG frame received: (\d+) bytes', line)
    if m: fr.append({'len': int(m.group(1)), 'gate': False}); continue
    m = re.search(r'(SUMMARY: .*)$', line)
    if m and got_summ is None: got_summ = m.group(1).strip()
    if not fr: continue
    m = re.search(r'TinyML OK: cloud_estimate=([0-9.]+) -> (\S+)', line)
    if m: fr[-1]['p'] = m.group(1); fr[-1]['cls'] = m.group(2)
    if 'CLOUD GATE:' in line: fr[-1]['gate'] = True
    m = re.search(r'SVS OK: quality=([0-9.]+) event=([0-9.]+) cost=([0-9.]+) SVS=([0-9.]+) -> (\S+)', line)
    if m: fr[-1].update(quality=float(m.group(1)), event=float(m.group(2)), cost=float(m.group(3)), svs=float(m.group(4)), act=m.group(5).replace('PROCESS/', ''))
    m = re.search(r'ACTION: (DISCARDED|ADDITIONAL COMPRESSION|TRANSMIT TO GROUND STATION)', line)
    if m: fr[-1]['action'] = m.group(1)
print('frames en el log: %d | frames esperados: %d' % (len(fr), len(exp)))
bad = 0; mx = 0.0
for i, e in enumerate(exp):
    if i >= len(fr): print(e['t'], 'FALTA en el log'); bad += 1; continue
    b = fr[i]; q = int(e['q']); gate = int(e['gate']); errs = []
    pe = '%d.%03d' % divmod((q + 128) * 1000 // 256, 1000)
    if b['len'] != int(e['len']): errs.append('len %d != %s' % (b['len'], e['len']))
    if b.get('p') != pe: errs.append('q: estimacion placa %s != esperada %s' % (b.get('p'), pe))
    if b.get('cls') != ('CLOUDY' if gate else 'CLEAR'): errs.append('etiqueta %s' % b.get('cls'))
    if b['gate'] != bool(gate): errs.append('linea CLOUD GATE: placa %s, esperada %s' % (b['gate'], bool(gate)))
    for k in ('quality', 'event', 'cost', 'svs'):
        if k not in b: errs.append(k + ' falta'); continue
        dlt = float(e[k]) - b[k]; mx = max(mx, abs(dlt))
        if not (-0.0002 <= dlt < 0.0101): errs.append('%s placa %.2f emulador %s' % (k, b[k], e[k]))
    if b.get('act') != e['act']: errs.append('decision %s != %s' % (b.get('act'), e['act']))
    if b.get('action') != AC[e['act']]: errs.append('ACTION %s != %s' % (b.get('action'), AC[e['act']]))
    print(e['t'], 'OK' if not errs else 'FALLA: ' + '; '.join(errs)); bad += bool(errs)
print('\nRESULTADO: %d de %d coinciden | max |dif| en decimales: %.4f (el truncado de printk puede dar hasta 0.01)' % (len(exp) - bad, len(exp), mx))
if summ is not None:
    print('SUMMARY previsto: ' + summ); print('SUMMARY placa   : ' + str(got_summ)); print('SUMMARY ' + ('IGUAL' if got_summ == summ else 'DISTINTO'))
