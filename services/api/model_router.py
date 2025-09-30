import os, httpx, asyncio
from sqlmodel import Session, select
from models import ModelEntry, init_db
DATABASE_URL = os.getenv("DATABASE_URL","sqlite:///./data/app.db")
engine = init_db(DATABASE_URL)

# maintain in-memory registry
MODEL_REGISTRY = {}

async def choose_model_and_call(messages, docs, model_hint=None):
    model_key = model_hint or "sailor-7b"
    model = MODEL_REGISTRY.get(model_key, list(MODEL_REGISTRY.values())[0])
    prompt = assemble_prompt(messages, docs)
    result = await call_model(model, prompt)
    if isinstance(result, dict):
        result['model'] = model.get('name')
    else:
        result = {'role':'assistant','content': result, 'model': model.get('name')}
    return result

def assemble_prompt(messages, docs):
    system = "You are an assistant. Use the provided context only. Cite sources inline like [1]. If not available, say you don't know."
    context = ""
    for i,d in enumerate(docs):
        context += f"[{i+1}] {d['title']} ({d['url']})\n{d['excerpt']}\n\n"
    conversation = ""
    for m in messages:
        conversation += f"{m['role']}: {m['content']}\n"
    return f"{system}\n\nContext:\n{context}\nConversation:\n{conversation}\nAssistant:"

async def call_model(model_cfg, prompt):
    payload = {"prompt": prompt, "max_tokens": model_cfg.get("max_tokens",512)}
    headers = {}
    if model_cfg.get("api_key"):
        headers["Authorization"] = f"Bearer {model_cfg['api_key']}"
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.post(model_cfg["url"], json=payload, headers=headers)
        if r.status_code != 200:
            return {"role":"assistant","content":"[model error]"}
        j = r.json()
        text = j.get("text") or j.get("generated_text") or j.get("answer") or ""
        return {"role":"assistant","content": text}

def reload_model_registry():
    global MODEL_REGISTRY
    MODEL_REGISTRY = {}
    with Session(engine) as s:
        rows = s.exec(select(ModelEntry).where(ModelEntry.enabled==True)).all()
        for r in rows:
            # build runtime config (for local models, infer local path + server url)
            # for simplicity, map local models to expected local inference endpoints
            # admin should deploy model server at a known URL or we can implement auto-server start later
            cfg = {"name": r.name, "local_path": r.local_path, "installed": r.installed, "enabled": r.enabled}
            MODEL_REGISTRY[r.name] = cfg

# call reload_model_registry() at import time
reload_model_registry()