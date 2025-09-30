# services/api/auth.py (extended)
import os, secrets, json, time
from fastapi import Request, HTTPException
from sqlmodel import Session, select
from models import Client, init_db
from passlib.context import CryptContext
import redis
import ipaddress

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")
engine = init_db(DATABASE_URL)

REDIS_URL = os.getenv("REDIS_URL","redis://localhost:6379/0")
redis_client = redis.from_url(REDIS_URL, decode_responses=True)

def hash_api_key(key: str) -> str:
    return pwd_context.hash(key)

def verify_api_key_hash(key: str, hashed: str) -> bool:
    return pwd_context.verify(key, hashed)

def get_client_by_api_key(api_key: str):
    with Session(engine) as session:
        stmt = select(Client)
        for c in session.exec(stmt):
            if not c.revoked and verify_api_key_hash(api_key, c.api_key_hash):
                return c
    return None

def _ip_in_whitelist(remote_ip: str, whitelist_json: str):
    if not whitelist_json:
        return True
    try:
        allowed = json.loads(whitelist_json)
    except Exception:
        return True
    try:
        ip = ipaddress.ip_address(remote_ip)
    except Exception:
        return False
    for entry in allowed:
        try:
            if '/' in entry:
                net = ipaddress.ip_network(entry, strict=False)
                if ip in net:
                    return True
            else:
                if ip == ipaddress.ip_address(entry):
                    return True
        except Exception:
            continue
    return False

def _rate_limit_allow(client: Client, remote_ip: str):
    # Token bucket in Redis: key rate:{client_id}
    key = f"rate:{client.id}"
    # tokens and last refill
    now = int(time.time())
    bucket = redis_client.hgetall(key)
    quota = client.quota_per_minute or 60
    burst = client.burst or 20
    refill_interval = 60  # seconds
    max_tokens = burst
    if not bucket:
        # initialize
        redis_client.hset(key, mapping={"tokens": str(max_tokens - 1), "last": str(now)})
        redis_client.expire(key, refill_interval*2)
        return True
    tokens = float(bucket.get("tokens", max_tokens))
    last = int(bucket.get("last", now))
    # refill
    elapsed = now - last
    tokens += (elapsed / refill_interval) * quota
    if tokens > max_tokens:
        tokens = max_tokens
    if tokens < 1.0:
        return False
    tokens -= 1.0
    redis_client.hset(key, mapping={"tokens": str(tokens), "last": str(now)})
    redis_client.expire(key, refill_interval*2)
    return True

async def require_api_key(request: Request):
    auth = None
    if "authorization" in request.headers:
        auth = request.headers.get("authorization")
        if auth.lower().startswith("bearer "):
            api_key = auth[7:]
        else:
            api_key = auth
    else:
        api_key = request.query_params.get("api_key")
    if not api_key:
        raise HTTPException(status_code=401, detail="Missing API key")
    client = get_client_by_api_key(api_key)
    if not client:
        raise HTTPException(status_code=403, detail="Invalid or revoked API key")
    # IP whitelist check
    remote_ip = request.client.host if request.client else ""
    if not _ip_in_whitelist(remote_ip, client.ip_whitelist):
        raise HTTPException(status_code=403, detail="IP not allowed")
    # rate limit
    if not _rate_limit_allow(client, remote_ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded")
    request.state.client = client
    return client

# helper for websockets
def get_client_by_api_key_simple(api_key: str):
    return get_client_by_api_key(api_key)
