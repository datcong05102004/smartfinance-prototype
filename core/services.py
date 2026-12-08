import hashlib, json, logging, os, time
from decimal import Decimal
import redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from fastapi import HTTPException
from core.db import engine, wallets, summaries, context_state
from core.repository import WalletRepository, TransactionRepository, SummaryRepository, ContextRepository, NotificationRepository

log = logging.getLogger('smartfinance')
cache = redis.Redis.from_url(os.environ['REDIS_URL'], socket_connect_timeout=.2, socket_timeout=.2, decode_responses=True)

class WalletService:
    def __init__(self): self.repo=WalletRepository()
    def apply(self, c, uid, data):
        w=self.repo.lock(c, uid, data['wallet_id'])
        amount=data['amount'] if data['type']=='INCOME' else -data['amount']
        balance=w['balance']+amount
        if abs(balance)>Decimal('9999999999999999.99'): raise HTTPException(422, 'Số dư vượt giới hạn')
        self.repo.set_balance(c, w['id'], balance)
        return balance

class SummaryWriter:
    def add(self,c,uid,data): SummaryRepository().add(c,uid,data)

class ContextVersionService:
    def bump(self,c,uid): return ContextRepository().bump(c,uid)
    def read(self,uid):
        # The first consistent read establishes one InnoDB snapshot for version and data.
        with engine.begin() as c:
            version=c.execute(select(context_state.c.context_version).where(context_state.c.user_id==uid)).scalar_one()
            key=f'context:{uid}:{version}'
            try:
                found=cache.get(key)
                if found: return {**json.loads(found),'source':'redis'}
            except redis.RedisError: pass
            ws=c.execute(select(wallets.c.id,wallets.c.name,wallets.c.balance).where(wallets.c.user_id==uid)).mappings().all()
            result={'context_version':version,'wallets':[{'id':w['id'],'name':w['name'],'balance':str(w['balance'])} for w in ws]}
            try: cache.setex(key,300,json.dumps(result))
            except redis.RedisError: pass
            return {**result,'source':'mysql'}

class TransactionService:
    def create(self,uid,key,payload,fault=None):
        data=payload.model_dump()
        encoded=payload.model_dump(mode='json'); encoded['amount']=format(data['amount'],'.2f')
        digest=hashlib.sha256(json.dumps(encoded,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        repo=TransactionRepository()
        for attempt in range(3):
            try:
                with engine.begin() as c:
                    repo.reserve_key(c,uid,key,digest)
                    cat=repo.category(c,data['category_id'])
                    if not cat or cat['type']!=data['type']: raise HTTPException(422,'Danh mục không phù hợp loại giao dịch')
                    balance=WalletService().apply(c,uid,data)
                    tid=repo.insert(c,uid,data)
                    if fault=='after_insert': raise RuntimeError('injected_after_insert')
                    SummaryWriter().add(c,uid,data)
                    if fault=='after_summary': raise RuntimeError('injected_after_summary')
                    version=ContextVersionService().bump(c,uid)
                    if fault=='after_version': raise RuntimeError('injected_after_version')
                    result={'transaction_id':tid,'balance_after':str(balance),'context_version':version,'replayed':False}
                    repo.finish_key(c,uid,key,tid,result)
                return result
            except IntegrityError as exc:
                if exc.orig.args[0]!=1062: raise
                with engine.connect() as c: old=repo.previous(c,uid,key)
                if not old: raise
                if old['request_hash']!=digest: raise HTTPException(409,'Khóa đã dùng cho nội dung khác')
                return {**old['response_json'],'replayed':True}
            except OperationalError as exc:
                if exc.orig.args[0] in (1205,1213) and attempt<2:
                    time.sleep(.02*(attempt+1)); continue
                raise HTTPException(503,'CSDL tạm thời chưa xử lý được, hãy thử lại cùng khóa')
        raise HTTPException(503,'Chưa xử lý được giao dịch')

class PostTransactionCoordinator:
    def run(self,uid,tid):
        # This is an observable integration seam, not a complete Budget/Goal implementation.
        try:
            with engine.begin() as c: NotificationRepository().mark(c,uid,tid)
        except Exception:
            log.exception('post_transaction_failed transaction_id=%s',tid)
