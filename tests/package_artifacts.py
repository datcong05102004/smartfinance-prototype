import hashlib,json,zipfile
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
data=json.loads((ROOT/'evidence'/'load_summary.json').read_text(encoding='utf-8'))
fig,ax=plt.subplots(figsize=(8.5,3.5),layout='constrained')
runs=data['runs'];xx=range(1,4)
ax.bar(xx,[r['p95_ms'] for r in runs],width=.52,color='#137a63',label='Measured P95')
ax.axhline(500,color='#ad4d44',linestyle='--',label='KB01 threshold: 500 ms')
for i,r in zip(xx,runs):ax.text(i,r['p95_ms']+12,f"{r['p95_ms']:.2f} ms",ha='center',fontsize=10)
ax.set(ylim=(0,570),xticks=list(xx),xticklabels=['Run 1','Run 2','Run 3'],ylabel='Response time (ms)',title='100 virtual users | independent wallets | 1 s think time')
ax.spines[['top','right']].set_visible(False);ax.legend(loc='upper right',frameon=False);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
fig.savefig(ROOT/'evidence'/'05-performance.png',dpi=160)
source=[]
for p in ROOT.rglob('*'):
    if not p.is_file():continue
    rel=p.relative_to(ROOT)
    if any(x in rel.parts for x in ['node_modules','__pycache__','evidence','.git']):continue
    if p.name in ['SHA256SUMS.txt'] or p.suffix=='.zip':continue
    source.append(p)
manifest='\n'.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT).as_posix()}' for p in sorted(source))+'\n'
(ROOT/'SHA256SUMS.txt').write_text(manifest,encoding='utf-8')
source.append(ROOT/'SHA256SUMS.txt')
with zipfile.ZipFile(ROOT.parent/'SmartFinance-Chuong5-MaNguon.zip','w',zipfile.ZIP_DEFLATED) as z:
    for p in source:z.write(p,'smartfinance-prototype/'+p.relative_to(ROOT).as_posix())
with zipfile.ZipFile(ROOT.parent/'SmartFinance-Chuong5-MinhChung.zip','w',zipfile.ZIP_DEFLATED) as z:
    for p in (ROOT/'evidence').rglob('*'):
        if p.is_file():z.write(p,'evidence/'+p.relative_to(ROOT/'evidence').as_posix())
for p in ROOT.parent.glob('SmartFinance-Chuong5-*.zip'):print(p.name,p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest())
