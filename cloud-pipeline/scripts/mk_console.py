# Genera docs/console/index.html con las 535 imagenes de val y el log de la placa.
import base64, io, json, os, re
import numpy as np
from PIL import Image
D = os.path.expanduser('~/vffe-cloud12p')
v = np.load(D + '/val.npz'); lens = np.load(D + '/board_val.npz')['L']
log = open('cloud-pipeline/frozen_test_plus/val535_placa.log', 'rb').read().decode('utf-8', 'replace')
inv = {'%d.%03d' % divmod((q + 128) * 1000 // 256, 1000): q + 128 for q in range(-128, 128)}
fr = []
for line in log.splitlines():
    if m := re.search(r'JPEG frame received: (\d+) bytes', line):
        fr.append({'len': int(m[1])})
    elif m := re.search(r'cloud_estimate=([0-9.]+)', line):
        fr[-1]['q'] = inv[m[1]] - 128
    elif line.startswith('ACTION:'):
        fr[-1]['d'] = int('DISCARDED' in line)
assert len(fr) == len(lens) == 535
assert all(x['len'] == int(lens[i]) and 'q' in x and 'd' in x for i, x in enumerate(fr))
f = v['F'][:, 0] + v['F'][:, 1]
data = [[x['q'], x['d'], x['len'], float(f[i]), int(f[i] >= 0.7)] for i, x in enumerate(fr)]
sheet = Image.new('RGB', (23 * 64, 24 * 64))
for i, a in enumerate(v['X']):
    img = np.clip(a.astype(np.float32) / 3500 * 255, 0, 255).astype(np.uint8)
    sheet.paste(Image.fromarray(img), (i % 23 * 64, i // 23 * 64))
buf = io.BytesIO(); sheet.save(buf, 'JPEG', quality=92)
years = ', '.join(sorted({str(s).split('_')[2][:4] for s in v['s2_id']}))

page = '''<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ANNITA-1: cloud filter replay</title>
<style>
:root{color-scheme:dark}
body{margin:0;background:#0D131C;color:#E8EDF4;font:15px/1.5 system-ui,sans-serif}
main{max-width:820px;margin:0 auto;padding:24px 16px}
h1{font-size:1.2rem;margin:0}
p{color:#9AA8BE}
a{color:#3FA9D6}
.card{background:#131B28;border:1px solid #243149;border-radius:8px;padding:16px;margin:14px 0}
.row{display:flex;gap:20px;flex-wrap:wrap;align-items:center}
#shot{width:256px;height:256px;image-rendering:pixelated;border-radius:6px}
#verdict{font-size:1.4rem;font-weight:600}
dl{display:grid;grid-template-columns:auto auto;gap:2px 18px;margin:10px 0 0;font-family:monospace}
dd{margin:0}
#strip{width:100%;height:34px;cursor:pointer;display:block}
button,select{background:#0F1622;color:inherit;border:1px solid #243149;border-radius:6px;padding:7px 14px;cursor:pointer}
input{flex:1;min-width:160px}
.key span{margin-right:14px;white-space:nowrap}
.key i{display:inline-block;width:10px;height:10px;margin-right:5px}
</style></head><body><main>
<h1>ANNITA-1: on-board cloud filter replay</h1>
<p>Recorded run on the i.MX RT1176: 535 validation images sent over UART. Model trained on CloudSEN12+.
A frame is discarded when q &ge; 52. Playback speed is not the board timing.</p>
<div class="card row">
<canvas id="shot" width="64" height="64" aria-label="current frame"></canvas>
<div><div id="verdict"></div><div id="note"></div>
<dl><dt>Frame</dt><dd id="n"></dd><dt>Model output q</dt><dd id="q"></dd><dt>Labelled cloud</dt><dd id="f"></dd>
<dt>JPEG size</dt><dd id="len"></dd></dl></div></div>
<div class="card"><dl id="tot"></dl></div>
<canvas id="strip" width="1070" height="34" aria-label="timeline"></canvas>
<p class="key" id="key"></p>
<div class="row"><button id="play">Play</button><button id="prev">Prev</button><button id="next">Next</button>
<button id="err">Next error</button>
<select id="speed" aria-label="speed"><option value="500">2 fps</option><option value="125" selected>8 fps</option>
<option value="33">30 fps</option></select><input id="pos" type="range" min="0" max="534" value="0" aria-label="frame"></div>
<p>Display images are brightened and are not the exact board input. Labelled cloud is the expert label;
&ge; 70% counts as cloudy. Contains modified Copernicus Sentinel data __YEARS__. Dataset: CloudSEN12+ (CC0).
<a href="https://github.com/AlejandroxConti/annita1/tree/main/cloud-pipeline">Code and results</a></p>
</main><script>
const D=__DATA__;
const K=[['Correct discard','#5B6A87'],['Correct transmit','#3FA9D6'],['False discard','#E3A857'],['Missed cloud','#E0606B']];
const kind=([q,d,len,f,y])=>d?(y?0:2):(y?3:1);
const $=id=>document.getElementById(id);
const sheet=new Image(); let i=0, timer=null;
function strip(){const c=$('strip').getContext('2d');c.clearRect(0,0,1070,34);
D.forEach((r,j)=>{c.fillStyle=K[kind(r)][1];c.fillRect(j*2,j>i?10:4,2,j>i?20:28)});
c.fillStyle='#fff';c.fillRect(i*2,0,2,34)}
function show(j){i=(j+D.length)%D.length;const [q,d,len,f]=D[i],k=kind(D[i]);
$('shot').getContext('2d').drawImage(sheet,i%23*64,Math.floor(i/23)*64,64,64,0,0,64,64);
$('verdict').textContent=d?'DISCARD':'TRANSMIT';$('verdict').style.color=K[k][1];$('note').textContent=K[k][0];
$('n').textContent=(i+1)+' / '+D.length;$('q').textContent=q;$('f').textContent=(Math.floor(f*1000)/10).toFixed(1)+'%';
$('len').textContent=len+' B';
let all=0,saved=0,drop=0,e1=0,e2=0;
D.slice(0,i+1).forEach(r=>{all+=r[2];if(r[1]){saved+=r[2];drop++}if(kind(r)==2)e1++;if(kind(r)==3)e2++});
$('tot').innerHTML=[['Frames discarded',drop+' of '+(i+1)],['JPEG bytes saved',saved+' of '+all+' ('+(100*saved/all).toFixed(1)+'%)'],
['False discards',e1],['Missed clouds',e2]].map(([a,b])=>'<dt>'+a+'</dt><dd>'+b+'</dd>').join('');
$('pos').value=i;strip()}
function stop(){clearInterval(timer);timer=null;$('play').textContent='Play'}
function play(){stop();$('play').textContent='Pause';timer=setInterval(()=>{if(i==D.length-1)stop();else show(i+1)},+$('speed').value)}
$('play').onclick=()=>{if(timer)stop();else{if(i==D.length-1)show(0);play()}};
$('speed').onchange=()=>{if(timer)play()};
$('prev').onclick=()=>{stop();show(i-1)};$('next').onclick=()=>{stop();show(i+1)};
$('err').onclick=()=>{stop();for(let s=1;s<=D.length;s++){const j=(i+s)%D.length;if(kind(D[j])>1){show(j);break}}};
$('pos').oninput=e=>{stop();show(+e.target.value)};
$('strip').onclick=e=>{stop();show(Math.min(534,Math.floor(e.offsetX/e.target.clientWidth*535)))};
$('key').innerHTML=K.map(([n,c])=>'<span><i style="background:'+c+'"></i>'+n+'</span>').join('');
sheet.onload=()=>show(0);
sheet.src='data:image/jpeg;base64,__SHEET__';
</script></body></html>'''
page = (page.replace('__YEARS__', years).replace('__DATA__', json.dumps(data, separators=(',', ':')))
        .replace('__SHEET__', base64.b64encode(buf.getvalue()).decode()))
open('docs/console/index.html', 'w').write(page)
n = [sum(1 for q, d, l, c, y in data if (d, bool(y)) == k) for k in ((1, True), (0, False), (1, False), (0, True))]
print('tipos:', n, '| bytes descartados', sum(r[2] for r in data if r[1]), 'de', sum(r[2] for r in data), '| KB', len(page) // 1024)
