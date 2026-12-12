import hashlib, re, os, sys
TFL = sys.argv[1]
OUT = os.path.expanduser(sys.argv[2])
b = open(TFL, 'rb').read()
rows = ['  ' + ', '.join('0x%02x' % x for x in b[i:i + 12]) for i in range(0, len(b), 12)]
cc = ('#include "water_land_model_data.h"\n\n'
      'alignas(16) const unsigned char g_water_land_model[] = {\n' + ',\n'.join(rows) + '\n};\n'
      'const unsigned int g_water_land_model_len = %d;\n' % len(b))
open(OUT + '/water_land_model_data.cc', 'w').write(cc)
t = open(OUT + '/water_land_model_data.cc').read()
body = t[t.index('{') + 1:t.index('};')]
back = bytes(int(x, 16) for x in re.findall(r'0x([0-9a-fA-F]{2})', body))
print('bytes', len(b), '| ida y vuelta igual:', back == b, '| len declarado:', re.search(r'_len = (\d+);', t).group(1))
print('sha256 del .tflite:', hashlib.sha256(b).hexdigest())
print('sha256 releido    :', hashlib.sha256(back).hexdigest())
