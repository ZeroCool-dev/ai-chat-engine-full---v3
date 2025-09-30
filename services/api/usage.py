from sqlmodel import Session
from models import UsageLog, Client, init_db
import os
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")
engine = init_db(DATABASE_URL)

def log_usage(client_id: int, path: str, method: str, tokens: int=0, model: str=None):
    u = UsageLog(client_id=client_id, path=path, method=method, tokens_used=tokens, model=model)
    with Session(engine) as s:
        s.add(u)
        client = s.get(Client, client_id)
        if client:
            client.usage_today = (client.usage_today or 0) + 1
            s.add(client)
        s.commit()
