import json, logging, os, time, uuid
from datetime import date
from decimal import Decimal
from typing import Literal
from fastapi import FastAPI, Depends, Header, HTTPException, BackgroundTasks, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from core.db import engine, wallets, categories, transactions, notifications
from core.auth import login, current_user
from core.services import TransactionService, ContextVersionService, PostTransactionCoordinator

app=FastAPI(title='SmartFinance Prototype',version='1.0.0')
logging.basicConfig(level=logging.INFO,format='%(message)s')
logger=logging.getLogger('smartfinance')

@app.middleware('http')
async def timing(request:Request,call_next):
    rid=str(uuid.uuid4()); start=time.perf_counter()
    response=await call_next(request)
    response.headers['X-Request-ID']=rid; response.headers['X-Core-Instance']=os.environ.get('INSTANCE_ID','core')
    logger.info(json.dumps({'request_id':rid,'path':request.url.path,'status':response.status_code,'latency_ms':round((time.perf_counter()-start)*1000,2),'instance':os.environ.get('INSTANCE_ID')}))
    return response

class Credentials(BaseModel):
    email:str
    password:str

class TransactionInput(BaseModel):
    wallet_id:int=Field(gt=0)
    type:Literal['INCOME','EXPENSE']
    amount:Decimal=Field(gt=0,max_digits=18,decimal_places=2)
    category_id:int=Field(gt=0)
    transaction_date:date
    note:str=Field(default='',max_length=500)

@app.get('/api/v1/health')
def health():
    with engine.connect() as c: c.execute(select(1))
    return {'status':'ok','instance':os.environ.get('INSTANCE_ID','core')}

@app.post('/api/v1/auth/login')
def sign_in(data:Credentials): return {'access_token':login(data.email,data.password),'token_type':'bearer'}

@app.get('/api/v1/wallets')
def list_wallets(uid:int=Depends(current_user)):
    with engine.connect() as c: return [dict(x) for x in c.execute(select(wallets).where(wallets.c.user_id==uid)).mappings()]

@app.get('/api/v1/categories')
def list_categories(uid:int=Depends(current_user)):
    with engine.connect() as c: return [dict(x) for x in c.execute(select(categories)).mappings()]

@app.post('/api/v1/transactions')
def create_transaction(data:TransactionInput,tasks:BackgroundTasks,uid:int=Depends(current_user),idempotency_key:str=Header(),x_test_fault:str|None=Header(default=None)):
    try: key=str(uuid.UUID(idempotency_key))
    except ValueError: raise HTTPException(422,'Idempotency-Key phải là UUID')
    if x_test_fault and os.environ.get('ENABLE_TEST_HOOKS')!='1': raise HTTPException(403,'Điểm thử lỗi đã tắt')
    try: result=TransactionService().create(uid,key,data,x_test_fault)
    except RuntimeError as exc:
        if str(exc).startswith('injected_'): return JSONResponse({'detail':'Lỗi chủ động để kiểm tra rollback'},status_code=503)
        raise
    if not result['replayed']: tasks.add_task(PostTransactionCoordinator().run,uid,result['transaction_id'])
    return JSONResponse(result,status_code=200 if result['replayed'] else 201)

@app.get('/api/v1/transactions')
def list_transactions(uid:int=Depends(current_user),page:int=Query(1,ge=1),page_size:int=Query(20,ge=1,le=100),wallet_id:int|None=None,type:Literal['INCOME','EXPENSE']|None=None,category_id:int|None=None,date_from:date|None=None,date_to:date|None=None,q:str=Query('',max_length=100)):
    clauses=[transactions.c.user_id==uid]
    if wallet_id: clauses.append(transactions.c.wallet_id==wallet_id)
    if type: clauses.append(transactions.c.type==type)
    if category_id: clauses.append(transactions.c.category_id==category_id)
    if date_from: clauses.append(transactions.c.transaction_date>=date_from)
    if date_to: clauses.append(transactions.c.transaction_date<=date_to)
    if q: clauses.append(transactions.c.note.contains(q,autoescape=True))
    with engine.connect() as c:
        total=c.execute(select(func.count()).select_from(transactions).where(*clauses)).scalar_one()
        rows=c.execute(select(transactions).where(*clauses).order_by(transactions.c.id.desc()).offset((page-1)*page_size).limit(page_size)).mappings().all()
    return {'items':[dict(x) for x in rows],'total':total,'page':page,'page_size':page_size}

@app.get('/api/v1/context')
def context(uid:int=Depends(current_user)): return ContextVersionService().read(uid)

@app.get('/api/v1/notifications')
def list_notifications(uid:int=Depends(current_user)):
    with engine.connect() as c: return [dict(x) for x in c.execute(select(notifications).where(notifications.c.user_id==uid).order_by(notifications.c.id.desc()).limit(20)).mappings()]
