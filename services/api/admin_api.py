import os, hashlib, secrets, time
from fastapi import APIRouter, HTTPException, Depends, Request, Form, UploadFile, File
from sqlmodel import Session, select
from models import Client, UsageLog, init_db, ModelEntry
from auth import hash_api_key, engine
from pydantic import BaseModel
# from model_tasks import download_and_install  # Celery task

from celery import Celery

celery_app = Celery(
    "worker",
    broker="redis://redis:6379/0",
    backend="redis://redis:6379/0",
)

ADMIN_KEY = os.getenv("ADMIN_API_KEY","admin-secret")
router = APIRouter(prefix="/admin", tags=["admin"])
db_engine = engine

class CreateClientReq(BaseModel):
    name: str
    quota_per_day: int = 1000

@router.post("/create_client")
def create_client(req: CreateClientReq, admin_key: str = Form(None)):
    if admin_key is None:
        raise HTTPException(status_code=401, detail="Missing admin key (form field 'admin_key')")
    if admin_key != ADMIN_KEY:
        raise HTTPException(status_code=403, detail="Invalid admin key")
    raw_key = secrets.token_urlsafe(32)
    hashed = hash_api_key(raw_key)
    client = Client(
        name=req.name,
        api_key_hash=hashed,
        quota_per_day=req.quota_per_day,
        quota_per_minute=req.quota_per_minute or 60,
        burst=req.burst or 20,
        ip_whitelist=json.dumps(req.ip_whitelist) if req.ip_whitelist else None
    )
    with Session(db_engine) as session:
        session.add(client)
        session.commit()
        session.refresh(client)
    return {"client_id": client.id, "api_key": raw_key, "name": client.name}

@router.post("/revoke_client")
def revoke_client(client_id: int = Form(...), admin_key: str = Form(None)):
    if admin_key != ADMIN_KEY:
        raise HTTPException(status_code=403)
    with Session(db_engine) as session:
        c = session.get(Client, client_id)
        if not c:
            raise HTTPException(status_code=404, detail="Not found")
        c.revoked = True
        session.add(c); session.commit()
    return {"status":"ok"}

@router.get("/stats")
def stats(admin_key: str = None):
    if admin_key != ADMIN_KEY:
        raise HTTPException(status_code=403)
    with Session(db_engine) as session:
        total_clients = session.exec(select(Client)).all()
        logs = session.exec(select(UsageLog)).all()
    return {"clients": [ {"id":c.id, "name":c.name, "revoked":c.revoked, "usage_today":c.usage_today} for c in total_clients ], "logs_count": len(logs) }

@router.get("/models")
def list_models(admin_key: str = None):
    if admin_key != ADMIN_KEY:
        raise HTTPException(status_code=403)
    with Session(db_engine) as s:
        items = s.exec(select(ModelEntry)).all()
    return {"models": [m.dict() for m in items]}

@router.post("/models/create")
def create_model(name: str = Form(...), source_url: str = Form(None), admin_key: str = Form(None)):
    if admin_key != ADMIN_KEY:
        raise HTTPException(status_code=403)
    item = ModelEntry(name=name, source_url=source_url)
    with Session(db_engine) as s:
        s.add(item); s.commit(); s.refresh(item)
    return {"model_id": item.id, "name": item.name}

# @router.post("/models/download")
# def download_model(model_id: int = Form(...), admin_key: str = Form(None)):
#     if admin_key != ADMIN_KEY:
#         raise HTTPException(status_code=403)
#     # enqueue download task
#     download_and_install.delay(model_id)
#     return {"status":"queued", "model_id": model_id}

@router.post("/models/download")
def download_model(model_id: int = Form(...), admin_key: str = Form(None)):
    if admin_key != ADMIN_KEY:
        raise HTTPException(status_code=403)
    # enqueue Celery task by name
    celery_app.send_task("model_tasks.download_and_install", args=[model_id])
    return {"status": "queued", "model_id": model_id}

@router.post("/models/enable")
def enable_model(model_id: int = Form(...), admin_key: str = Form(None)):
    if admin_key != ADMIN_KEY:
        raise HTTPException(status_code=403)
    with Session(db_engine) as s:
        m = s.get(ModelEntry, model_id)
        if not m or not m.installed:
            raise HTTPException(status_code=400, detail="not installed")
        m.enabled = True
        s.add(m); s.commit()
    # optionally publish a Redis message to signal router to reload
    return {"status":"enabled", "model_id": model_id}

@router.post("/models/disable")
def disable_model(model_id: int = Form(...), admin_key: str = Form(None)):
    if admin_key != ADMIN_KEY:
        raise HTTPException(status_code=403)
    with Session(db_engine) as s:
        m = s.get(ModelEntry, model_id)
        if not m:
            raise HTTPException(status_code=404)
        m.enabled = False; s.add(m); s.commit()
    return {"status":"disabled", "model_id": model_id}