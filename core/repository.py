from datetime import datetime, timezone
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.dialects.mysql import insert
from core.db import wallets, transactions, summaries, context_state, idem, categories, notifications

def now(): return datetime.now(timezone.utc).replace(tzinfo=None)

class WalletRepository:
    def lock(self, c, uid, wid):
        w = c.execute(select(wallets).where(wallets.c.id==wid, wallets.c.user_id==uid).with_for_update()).mappings().first()
        if not w or not w['active']: raise HTTPException(404, 'Không tìm thấy ví đang hoạt động')
        return w
    def set_balance(self, c, wid, balance):
        c.execute(update(wallets).where(wallets.c.id==wid).values(balance=balance))

class TransactionRepository:
    def reserve_key(self, c, uid, key, digest):
        c.execute(idem.insert().values(user_id=uid, idem_key=key, request_hash=digest, created_at=now()))
    def previous(self, c, uid, key):
        return c.execute(select(idem).where(idem.c.user_id==uid, idem.c.idem_key==key)).mappings().first()
    def insert(self, c, uid, data):
        return c.execute(transactions.insert().values(user_id=uid, created_at=now(), **data)).inserted_primary_key[0]
    def finish_key(self, c, uid, key, tid, response):
        c.execute(update(idem).where(idem.c.user_id==uid, idem.c.idem_key==key).values(transaction_id=tid, response_json=response))
    def category(self, c, cid):
        return c.execute(select(categories).where(categories.c.id==cid)).mappings().first()

class SummaryRepository:
    def add(self, c, uid, data):
        inc = data['amount'] if data['type']=='INCOME' else Decimal(0)
        exp = data['amount'] if data['type']=='EXPENSE' else Decimal(0)
        q=insert(summaries).values(user_id=uid, wallet_id=data['wallet_id'], category_id=data['category_id'], year_month=data['transaction_date'].strftime('%Y-%m'), total_income=inc, total_expense=exp, tx_count=1)
        c.execute(q.on_duplicate_key_update(total_income=summaries.c.total_income+inc, total_expense=summaries.c.total_expense+exp, tx_count=summaries.c.tx_count+1))

class ContextRepository:
    def bump(self, c, uid):
        c.execute(update(context_state).where(context_state.c.user_id==uid).values(context_version=context_state.c.context_version+1))
        return c.execute(select(context_state.c.context_version).where(context_state.c.user_id==uid)).scalar_one()

class NotificationRepository:
    def mark(self, c, uid, tid):
        q=insert(notifications).values(user_id=uid, transaction_id=tid, content='Giao dịch đã được ghi nhận. Đã chạy điểm điều phối P13.', created_at=now())
        c.execute(q.on_duplicate_key_update(transaction_id=tid))
