import hashlib, hmac, os
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from core.db import engine, users

bearer = HTTPBearer(auto_error=False)
SECRET = os.environ['JWT_SECRET']

def password_hash(password):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), b'smartfinance-demo-only', 150000).hex()

def login(email, password):
    with engine.connect() as c:
        u = c.execute(select(users).where(users.c.email == email)).mappings().first()
    if not u or not hmac.compare_digest(u['password_hash'], password_hash(password)):
        raise HTTPException(401, 'Email hoặc mật khẩu không đúng')
    return jwt.encode({'sub':str(u['id']), 'exp':datetime.now(timezone.utc)+timedelta(minutes=15), 'iss':'smartfinance-prototype'}, SECRET, algorithm='HS256')

def current_user(auth: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        if not auth: raise ValueError()
        data = jwt.decode(auth.credentials, SECRET, algorithms=['HS256'], issuer='smartfinance-prototype', options={'require':['exp','sub','iss']})
        return int(data['sub'])
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(401, 'Phiên đăng nhập không hợp lệ hoặc đã hết hạn')
