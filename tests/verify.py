"""Integration tests against the real MySQL + two Core + Nginx deployment.
Run with ENABLE_TEST_HOOKS=1. Only synthetic users 101..103 are written.
"""
import asyncio, json, sys, time, uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
import httpx, pymysql

ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:18085/api/v1/'
def connect(): return pymysql.connect(host='127.0.0.1',port=13316,user='finance',password='local-demo-db-only',database='smartfinance',cursorclass=pymysql.cursors.DictCursor)
def snapshot(uid):
    with connect() as c, c.cursor() as q:
        q.execute('SELECT balance FROM wallets WHERE id=%s',(uid,)); balance=str(q.fetchone()['balance'])
        q.execute('SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN type="INCOME" THEN amount ELSE -amount END),0) delta FROM transactions WHERE user_id=%s',(uid,)); tx=q.fetchone()
        q.execute('SELECT context_version FROM ai_context_state WHERE user_id=%s',(uid,)); version=q.fetchone()['context_version']
        q.execute('SELECT COALESCE(SUM(total_income),0) inc,COALESCE(SUM(total_expense),0) exp,COALESCE(SUM(tx_count),0) n FROM monthly_summaries WHERE user_id=%s',(uid,)); summary=q.fetchone()
        q.execute('SELECT COUNT(*) n FROM idempotency_keys WHERE user_id=%s',(uid,)); keys=q.fetchone()['n']
    return {'balance':balance,'count':tx['n'],'delta':str(tx['delta']),'version':version,'summary':{k:str(v) for k,v in summary.items()},'keys':keys}

async def token(client,uid):
    r=await client.post(BASE+'auth/login',json={'email':f'demo{uid}@smartfinance.test','password':'Demo@12345'}); r.raise_for_status()
    return r.json()['access_token']
def payload(uid,amount='100000',kind='EXPENSE'):
    return {'wallet_id':uid,'type':kind,'amount':amount,'category_id':1 if kind=='INCOME' else 2,'transaction_date':'2026-12-07','note':'Kiểm thử tự động – dữ liệu giả lập'}
async def post(c,t,data,key=None,fault=None):
    h={'Authorization':'Bearer '+t,'Idempotency-Key':key or str(uuid.uuid4())}
    if fault:h['X-Test-Fault']=fault
    return await c.post(BASE+'transactions',json=data,headers=h)

async def main():
    results=[]; instances=set()
    async with httpx.AsyncClient(timeout=60,limits=httpx.Limits(max_connections=120,max_keepalive_connections=120)) as c:
        tokens={u:await token(c,u) for u in (101,102,103)}
        async def check(name,fn):
            begin=time.perf_counter()
            try:
                details=await fn(); results.append({'case':name,'passed':True,'details':details,'duration_ms':round((time.perf_counter()-begin)*1000,2)})
            except Exception as exc:
                results.append({'case':name,'passed':False,'error':repr(exc)})
            print(json.dumps(results[-1],ensure_ascii=False),flush=True)
        async def normal(kind,amount):
            before=snapshot(101);r=await post(c,tokens[101],payload(101,amount,kind)); assert r.status_code==201,r.text
            instances.add(r.headers['x-core-instance']);after=snapshot(101)
            delta=Decimal(amount)*(1 if kind=='INCOME' else -1)
            assert Decimal(after['balance'])==Decimal(before['balance'])+delta
            assert after['count']==before['count']+1 and after['version']==before['version']+1
            assert Decimal(after['summary']['inc' if kind=='INCOME' else 'exp'])==Decimal(before['summary']['inc' if kind=='INCOME' else 'exp'])+Decimal(amount)
            return {'before':before,'after':after,'response':r.json()}
        await check('TC01 Thu 500000',lambda:normal('INCOME','500000'))
        await check('TC02 Chi 150000',lambda:normal('EXPENSE','150000'))
        async def invalid():
            before=snapshot(101);codes=[]
            values=[{**payload(101),'amount':'0'},{**payload(101),'amount':'-1'},{**payload(101),'amount':'0.001'},{**payload(101),'category_id':1},{k:v for k,v in payload(101).items() if k!='transaction_date'}]
            for x in values:
                r=await post(c,tokens[101],x);codes.append(r.status_code);assert r.status_code==422,r.text
            assert snapshot(101)==before
            return {'statuses':codes,'database_unchanged':True}
        await check('TC03 Du lieu khong hop le',invalid)
        async def permissions():
            before=snapshot(102);r=await post(c,tokens[101],payload(102));assert r.status_code==404,r.text
            read=await c.get(BASE+'transactions?wallet_id=102',headers={'Authorization':'Bearer '+tokens[101]});assert read.status_code==200 and read.json()['total']==0
            unauth=await c.post(BASE+'transactions',json=payload(101),headers={'Idempotency-Key':str(uuid.uuid4())});assert unauth.status_code==401
            assert snapshot(102)==before
            return {'cross_user_write':r.status_code,'cross_user_read_count':0,'unauthenticated':unauth.status_code}
        await check('TC04 Phan quyen',permissions)
        async def replay():
            before=snapshot(101);k=str(uuid.uuid4());a=await post(c,tokens[101],payload(101),k);b=await post(c,tokens[101],payload(101),k);bad=await post(c,tokens[101],payload(101,'100001'),k)
            assert [a.status_code,b.status_code,bad.status_code]==[201,200,409]
            assert a.json()['transaction_id']==b.json()['transaction_id'];after=snapshot(101)
            assert after['count']==before['count']+1 and after['version']==before['version']+1
            return {'statuses':[a.status_code,b.status_code,bad.status_code],'same_transaction_id':True,'before':before,'after':after}
        await check('TC05 Gui lai va xung dot noi dung',replay)
        async def rollback():
            cases=[]
            for fault in ['after_insert','after_summary','after_version']:
                before=snapshot(101);k=str(uuid.uuid4());r=await post(c,tokens[101],payload(101,'1'),k,fault);assert r.status_code==503,r.text
                assert snapshot(101)==before, fault
                retry=await post(c,tokens[101],payload(101,'1'),k);assert retry.status_code==201
                cases.append({'fault':fault,'rolled_back':True,'retry_status':retry.status_code})
            return cases
        await check('TC06 Rollback tai 3 diem',rollback)
        async def concurrent_unique():
            before=snapshot(103)
            rr=await asyncio.gather(*[post(c,tokens[103],payload(103,'2000' if i%2==0 else '1000','INCOME' if i%2==0 else 'EXPENSE')) for i in range(100)])
            assert all(r.status_code==201 for r in rr),[r.text for r in rr if r.status_code!=201]
            instances.update(r.headers['x-core-instance'] for r in rr)
            after=snapshot(103);assert Decimal(after['balance'])==Decimal(before['balance'])+50000
            assert after['count']==before['count']+100 and after['version']==before['version']+100
            return {'requests':100,'created':100,'expected_delta':'50000','before':before,'after':after}
        await check('TC07 100 giao dich khac khoa dong thoi cung vi',concurrent_unique)
        async def concurrent_same():
            before=snapshot(103);k=str(uuid.uuid4());rr=await asyncio.gather(*[post(c,tokens[103],payload(103,'1000'),k) for _ in range(100)])
            assert sum(r.status_code==201 for r in rr)==1
            assert sum(r.status_code==200 for r in rr)==99
            assert len({r.json()['transaction_id'] for r in rr})==1
            after=snapshot(103);assert after['count']==before['count']+1 and after['version']==before['version']+1 and Decimal(after['balance'])==Decimal(before['balance'])-1000
            return {'requests':100,'created':1,'replayed':99,'unique_transaction_ids':1,'before':before,'after':after}
        await check('TC07b 100 yeu cau cung khoa dong thoi',concurrent_same)
        async def context():
            h={'Authorization':'Bearer '+tokens[102]};samples=[]
            old=(await c.get(BASE+'context',headers=h)).json()
            hit=(await c.get(BASE+'context',headers=h)).json();assert hit['source']=='redis'
            for i in range(100):
                r=await post(c,tokens[102],payload(102,'1'));assert r.status_code==201
                ctx=(await c.get(BASE+'context',headers=h)).json();assert ctx['context_version']==r.json()['context_version'];assert ctx['wallets'][0]['balance']==r.json()['balance_after']
                samples.append({'transaction_id':r.json()['transaction_id'],'version':ctx['context_version'],'balance':ctx['wallets'][0]['balance']})
            return {'initial_version':old['context_version'],'cache_hit_observed':True,'fresh_reads':100,'stale_reads':0,'samples':samples}
        await check('TC08 100 luot doc ngu canh sau commit',context)
        async def postprocess():
            r=await post(c,tokens[101],payload(101,'1'));r.raise_for_status();tid=r.json()['transaction_id']
            for _ in range(20):
                rows=(await c.get(BASE+'notifications',headers={'Authorization':'Bearer '+tokens[101]})).json()
                if any(x['transaction_id']==tid for x in rows):return {'transaction_id':tid,'coordinator_marker_found':True,'scope':'P13 seam only; not budget/goal/email'}
                await asyncio.sleep(.1)
            raise AssertionError('No coordinator marker')
        await check('TC09 Diem tich hop P13 sau commit',postprocess)
        async def reconcile():
            out=[]
            for uid in (101,102,103):
                s=snapshot(uid);assert Decimal(s['balance'])==Decimal(1000000)+Decimal(s['delta'])
                assert s['count']==s['version']==int(s['summary']['n'])==s['keys']
                assert Decimal(s['summary']['inc'])-Decimal(s['summary']['exp'])==Decimal(s['delta'])
                out.append({'uid':uid,'snapshot':s,'balance_error':'0.00'})
            return out
        await check('DB Doi soat lich su so du tong hop version va khoa',reconcile)
    report={'local_time':datetime.now(timezone(timedelta(hours=7))).isoformat(),'base_url':BASE,'instances_observed':sorted(instances),'passed':sum(x['passed'] for x in results),'total':len(results),'cases':results}
    (ROOT/'evidence'/'functional.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('RESULT',report['passed'], '/', report['total'])
    if report['passed']!=report['total']:sys.exit(1)

if __name__=='__main__':asyncio.run(main())
