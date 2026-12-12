import os, sys
p = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/vffe-rt1170/my_apps/cloud_v5/src/main.c')
s = open(p).read()
edits = [
 ("#define MAX_PAYLOAD_FOR_COST 8192\n",
  "#define MAX_PAYLOAD_FOR_COST 8192\n\n/* Cloud gate: discard when the cloud-fraction estimate is >= 11/16, i.e. model\n * output q >= 48 (int8, scale 1/256, zero point -128). 11/16 is exact in float. */\n#define CLOUD_GATE_PROB 0.6875f\n"),
 ("\t\tprob_water * 100.0f;\n", "\t\t(1.0f - prob_water) * 100.0f;\n"),
 ("\t\tsvs = 100.0f;\n\t}\n",
  "\t\tsvs = 100.0f;\n\t}\n\n\tif (prob_water >= CLOUD_GATE_PROB) {\n\t\tprintk(\"CLOUD GATE: estimate >= 0.6875 -> DISCARD\\n\");\n\t\tsvs = 0.0f;\n\t} else {\n\t\t/* Rule B: below the cloud gate everything is transmitted. Quality and\n\t\t * cost are still printed but do not decide (not validated for clouds). */\n\t\tsvs = 100.0f;\n\t}\n"),
 ("ret_tinyml);\n\t}\n", "ret_tinyml);\n\t\treturn;\n\t}\n"),
 ("(prob_water > 0.5f) ?", "(prob_water >= CLOUD_GATE_PROB) ?"),
 ("\"WATER\" :", "\"CLOUDY\" :"),
 ("\"LAND\";", "\"CLEAR\";"),
 ("\"TinyML OK: water_probability=%d.%03u \"", "\"TinyML OK: cloud_estimate=%d.%03u \""),
 ("\tfloat prob_water = 0.0f;\n", "\t/* Legacy name: this now holds the cloud-fraction estimate from the model. */\n\tfloat prob_water = 0.0f;\n"),
]
for old, new in edits:
    n = s.count(old)
    if n != 1:
        sys.exit('ABORTO: el anclaje %r aparece %d veces (se esperaba 1). No se escribio nada.' % (old, n))
    s = s.replace(old, new)
open(p, 'w').write(s)
print('parcheado: %d ediciones' % len(edits))
