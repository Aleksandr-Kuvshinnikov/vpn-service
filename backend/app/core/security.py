import secrets
import hashlib
import jwt
from datetime import datetime, timezone, timedelta
from pwdlib import PasswordHash
from app.core.config import settings
from app.core.exceptions import InvalidToken

password_hasher = PasswordHash.recommended()



def hash_password(password: str) -> str:
    return password_hasher.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)



def create_access_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.access_token_ttl_minutes)
    payload = {
            "exp" : expire,
            "sub" : str(user_id),
            "iat" : now,
            "type": "access"
            }

    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)



def decode_access_token(token: str) -> int:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])

    except jwt.PyJWTError:
        raise InvalidToken()

    if payload.get('type') != 'access':
        raise InvalidToken()

    return int(payload['sub'])



def generate_refresh_token() -> str:
    return secrets.token_urlsafe(32)

def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()