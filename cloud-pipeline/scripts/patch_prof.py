import os, sys
d = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/vffe-rt1170/my_apps/cloud_v5_prof/src')
def patch(name, edits):
    p = os.path.join(d, name); s = open(p).read()
    for old, new in edits:
        n = s.count(old)
        if n != 1:
            sys.exit('ABORTO en %s: el anclaje %r aparece %d veces (se esperaba 1). No se escribio nada.' % (name, old, n))
    for old, new in edits:
        s = s.replace(old, new)
    open(p, 'w').write(s)
    print('%s: %d ediciones' % (name, len(edits)))
patch('main.c', [
 ("static volatile bool pxp_done;\n",
  "static volatile bool pxp_done;\n\n/* PROF: ciclos del contador de SysTick (reloj del nucleo) */\nstatic volatile uint32_t prof_pxp_t0, prof_pxp_cb, prof_pxp_poll, prof_dec, prof_iqa, prof_feat;\nextern volatile uint32_t prof_ml_in, prof_ml_inv;\n"),
 ("\tpxp_done = true;\n", "\tprof_pxp_cb = k_cycle_get_32() - prof_pxp_t0;\n\tpxp_done = true;\n"),
 ("\tpxp_done = false;\n", "\tpxp_done = false;\n\tprof_pxp_t0 = k_cycle_get_32();\n"),
 ("\tif (!pxp_done) {\n", "\tprof_pxp_poll = k_cycle_get_32() - prof_pxp_t0;\n\n\tif (!pxp_done) {\n"),
 ("\tt0 = k_uptime_get();\n\n\textract_luminance_green(",
  "\tuint32_t c_iqa0 = k_cycle_get_32();\n\tt0 = k_uptime_get();\n\n\textract_luminance_green("),
 ("\tt1 = k_uptime_get();\n\n\tfloat sharpness_norm",
  "\tprof_iqa = k_cycle_get_32() - c_iqa0;\n\tt1 = k_uptime_get();\n\n\tfloat sharpness_norm"),
 ("\tt0 = k_uptime_get();\n\n\textract_rgb565_histograms(",
  "\tuint32_t c_feat0 = k_cycle_get_32();\n\tt0 = k_uptime_get();\n\n\textract_rgb565_histograms("),
 ("\tt1 = k_uptime_get();\n\n\tfloat roi_blue_dom_avg",
  "\tprof_feat = k_cycle_get_32() - c_feat0;\n\tt1 = k_uptime_get();\n\n\tfloat roi_blue_dom_avg"),
 ("\tres = jd_prepare(\n", "\tuint32_t c_dec0 = k_cycle_get_32();\n\n\tres = jd_prepare(\n"),
 ("\tframes_decoded++;\n", "\tprof_dec = k_cycle_get_32() - c_dec0;\n\tframes_decoded++;\n"),
 ("\trun_svs_decision_engine(\n\t\tquality_score,\n\t\tprob_water,\n\t\tlen);\n}",
  "\trun_svs_decision_engine(\n\t\tquality_score,\n\t\tprob_water,\n\t\tlen);\n\n"
  "\tprintk(\"PROF: dec=%u pxp=%u pxpcb=%u iqa=%u feat=%u mlin=%u mlinv=%u\\n\",\n"
  "\t       (unsigned)prof_dec, (unsigned)prof_pxp_poll, (unsigned)prof_pxp_cb,\n"
  "\t       (unsigned)prof_iqa, (unsigned)prof_feat,\n"
  "\t       (unsigned)prof_ml_in, (unsigned)prof_ml_inv);\n}"),
 ("\tprintk(\"TinyML: ready\\n\");\n",
  "\tprintk(\"TinyML: ready\\n\");\n\tprintk(\"PROF: hz=%u\\n\", (unsigned)sys_clock_hw_cycles_per_sec());\n"),
])
patch('tinyml_classifier.cpp', [
 ("namespace {\n", "extern \"C\" {\nvolatile uint32_t prof_ml_in;\nvolatile uint32_t prof_ml_inv;\n}\n\nnamespace {\n"),
 ("\tfor (int oy = 0; oy < MODEL_IMG_SIZE; oy++) {\n",
  "\tuint32_t c_ml0 = k_cycle_get_32();\n\n\tfor (int oy = 0; oy < MODEL_IMG_SIZE; oy++) {\n"),
 ("\tTfLiteStatus invoke_status = interpreter->Invoke();\n",
  "\tuint32_t c_ml1 = k_cycle_get_32();\n\tprof_ml_in = c_ml1 - c_ml0;\n\tTfLiteStatus invoke_status = interpreter->Invoke();\n\tprof_ml_inv = k_cycle_get_32() - c_ml1;\n"),
])
