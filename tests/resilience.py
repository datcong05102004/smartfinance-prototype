import asyncio,json,subprocess
from pathlib import Path
import httpx
from verify import BASE,token,payload,post,snapshot

ROOT=Path(__file__).resolve().parents[1]
async def main():
    report={}
    async with httpx.AsyncClient(timeout=30) as c:
        t=await token(c,102);h={'Authorization':'Bearer '+t}
        before=(await c.get(BASE+'context',headers=h)).json()
        subprocess.run(['docker','compose','stop','redis'],cwd=ROOT,check=True,capture_output=True)
        try:
            fresh=[]
            for _ in range(10):
                r=await post(c,t,payload(102,'1'));assert r.status_code==201
                ctx=(await c.get(BASE+'context',headers=h)).json()
                assert ctx['source']=='mysql' and ctx['context_version']==r.json()['context_version'] and ctx['wallets'][0]['balance']==r.json()['balance_after']
                fresh.append({'version':ctx['context_version'],'source':ctx['source']})
            report={'redis_stopped':True,'successful_writes':10,'fresh_reads':10,'stale_reads':0,'before_version':before['context_version'],'samples':fresh,'scope':'Redis outage only. AI provider failover not implemented or claimed.'}
        finally:
            subprocess.run(['docker','compose','start','redis'],cwd=ROOT,check=True,capture_output=True)
        (ROOT/'evidence'/'resilience.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report))

if __name__=='__main__':asyncio.run(main())
