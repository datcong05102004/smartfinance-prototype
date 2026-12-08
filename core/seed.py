from sqlalchemy import select
from core.db import engine,meta,users,wallets,categories,context_state
from core.auth import password_hash

meta.create_all(engine)
with engine.begin() as c:
    if not c.execute(select(users.c.id).limit(1)).first():
        hashed=password_hash('Demo@12345')
        c.execute(categories.insert(),[{'id':1,'name':'Lương & thu nhập','type':'INCOME'},{'id':2,'name':'Ăn uống','type':'EXPENSE'},{'id':3,'name':'Di chuyển','type':'EXPENSE'},{'id':4,'name':'Mua sắm','type':'EXPENSE'}])
        for uid in range(1,105):
            c.execute(users.insert().values(id=uid,email=f'demo{uid}@smartfinance.test',password_hash=hashed))
            c.execute(wallets.insert().values(id=uid,user_id=uid,name='Ví cá nhân',currency='VND',initial_balance=1000000,balance=1000000,active=1))
            c.execute(context_state.insert().values(user_id=uid,context_version=0))
print('Seed complete: 104 synthetic users; no real financial data.')
