import asyncio, csv, json, math, time, uuid
from datetime import datetime,timezone,timedelta
from pathlib import Path
import httpx
from verify import BASE,token,payload,snapshot

ROOT=Path(__file__).resolve().parents[1]
def percentile(a,p):return sorted(a)[max(0,math.ceil(len(a)*p)-1)] if a else None
async def main():
    rows=[];results=[];begin_local=datetime.now(timezone(timedelta(hours=7))).isoformat()
    async with httpx.AsyncClient(timeout=30,limits=httpx.Limits(max_connections=150,max_keepalive_connections=120)) as c:
        sem=asyncio.Semaphore(10)
        async def get_token(uid):
            async with sem:return uid,await token(c,uid)
        tokens=dict(await asyncio.gather(*[get_token(u) for u in range(1,101)]))
        async def phase(run,duration,record):
            started=time.perf_counter();end=started+duration
            async def vu(uid):
                await asyncio.sleep((uid%20)*.05) # stagger initial arrivals across one second
                n=0
                while time.perf_counter()<end:
                    n+=1;key=str(uuid.uuid4());at=time.perf_counter()
                    try:
                        r=await c.post(BASE+'transactions',json=payload(uid,'1','INCOME' if n%2 else 'EXPENSE'),headers={'Authorization':'Bearer '+tokens[uid],'Idempotency-Key':key})
                        status=r.status_code;instance=r.headers.get('x-core-instance','');err='' if status==201 else r.text[:200]
                    except Exception as ex:status=0;instance='';err=repr(ex)
                    latency=(time.perf_counter()-at)*1000
                    if record:rows.append({'run':run,'uid':uid,'idempotency_key':key,'elapsed_s':round(at-started,3),'latency_ms':round(latency,3),'status':status,'instance':instance,'error':err})
                    await asyncio.sleep(1)
            await asyncio.gather(*[vu(u) for u in range(1,101)])
            elapsed=time.perf_counter()-started
            if record:
                rr=[x for x in rows if x['run']==run];ok=[x['latency_ms'] for x in rr if x['status']==201]
                result={'run':run,'configured_seconds':duration,'actual_seconds_including_drain':round(elapsed,2),'vus':100,'think_time_seconds':1,'requests':len(rr),'successes':len(ok),'errors':len(rr)-len(ok),'p50_ms':percentile(ok,.5),'p95_ms':percentile(ok,.95),'p99_ms':percentile(ok,.99),'throughput_rps':round(len(rr)/elapsed,2),'kb01_pass':len(ok)==len(rr) and percentile(ok,.95)<=500}
                results.append(result);print(json.dumps(result),flush=True)
        print('Warm-up 60 seconds; 100 VUs; 1 second think time',flush=True)
        await phase(0,60,False)
        for run in range(1,4):await phase(run,60,True)
    with (ROOT/'evidence'/'load_samples.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    errors=[]
    for uid in range(1,101):
        s=snapshot(uid)
        if float(s['balance'])!=1000000+float(s['delta']) or not(s['count']==s['version']==int(s['summary']['n'])==s['keys']):errors.append({'uid':uid,'snapshot':s})
    report={'local_start':begin_local,'warmup_seconds':60,'runs':results,'post_load_reconciliation':{'wallets':100,'errors':errors},'scope':'Local Docker single host, 100 active users, independent wallets, HTTP localhost through Nginx. Does not establish production capacity or 99% monthly availability.'}
    (ROOT/'evidence'/'load_summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('DONE',json.dumps(report),flush=True)

if __name__=='__main__':asyncio.run(main())
