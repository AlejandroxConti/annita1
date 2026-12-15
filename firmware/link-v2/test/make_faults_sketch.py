import os, sys
H = os.path.expanduser('~/annita1')
src = H + '/esp32/sd-replay/sd-replay.ino'
dstdir = H + '/esp32/sd-replay-faults'
s = open(src).read()
edits = [
 ('#include "annita_link.h"\n', '#include "annita_link.h"\n#include "fault_plan.h"\n'),
 ("uint8_t *frame = (uint8_t *)ps_malloc(n + LINK_OVERHEAD);", "uint8_t *frame = (uint8_t *)ps_malloc(n + LINK_OVERHEAD + PLAN_EXTRA);"),
 ("if (!frame) frame = (uint8_t *)malloc(n + LINK_OVERHEAD);", "if (!frame) frame = (uint8_t *)malloc(n + LINK_OVERHEAD + PLAN_EXTRA);"),
 ("  LinkSerial.write(frame, fn);\n",
  "  int kind = plan_kind(sent_seq);\n  size_t fsend = plan_apply(kind, frame, fn);\n  LinkSerial.write(frame, fsend);\n"),
 ('"Frame sent: #%u %s %u bytes JPEG, seq %u, crc16 0x%04x\\n"', '"Frame sent: #%u %s %u bytes JPEG, seq %u, crc16 0x%04x, fault %s\\n"'),
 ("(unsigned)sent_seq, (unsigned)crc16);", "(unsigned)sent_seq, (unsigned)crc16, plan_name(kind));"),
]
for old, new in edits:
    n = s.count(old)
    if n != 1:
        sys.exit('ABORTO: el anclaje %r aparece %d veces (se esperaba 1). No se escribio nada.' % (old[:60], n))
for old, new in edits:
    s = s.replace(old, new)
s = s.replace("(protocol v2, see annita_link.h)", "(protocol v2, see annita_link.h) - FAULT CAMPAIGN VARIANT: damages 1 frame in 5 on purpose, see fault_plan.h")
os.makedirs(dstdir, exist_ok=True)
open(dstdir + '/sd-replay-faults.ino', 'w').write(s)
print('sd-replay-faults.ino generado: %d ediciones' % len(edits))
