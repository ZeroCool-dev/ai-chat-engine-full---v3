import os, time, asyncio, json
from fastapi import FastAPI, WebSocket, BackgroundTasks, Request, Depends, Form, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel
from typing import List, Optional
from model_router import choose_model_and_call
from retriever import retrieve_topk
from judge import classify_need_web
from celery import Celery
from auth import require_api_key
from admin_api import router as admin_router
from usage import log_usage

QDRANT_URL = os.getenv("QDRANT_URL","http://localhost:6333")
REDIS_URL = os.getenv("REDIS_URL","redis://localhost:6379/0")
SCRAPER_QUEUE = "scraper_tasks"

celery_app = Celery("scraper_tasks", broker=REDIS_URL, backend=REDIS_URL)
celery_app.conf.task_routes = {"scraper_worker.scrape_and_index_task": {"queue": SCRAPER_QUEUE}}

app = FastAPI(title="AI Chat Engine - Orchestrator")
app.include_router(admin_router)

if not os.path.exists("static"):
    os.makedirs("static")
app.mount("/static", StaticFiles(directory="static"), name="static")

class Message(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    tenant_id: Optional[str]
    user_id: Optional[str]
    conversation_id: Optional[str]
    messages: List[Message]
    model_hint: Optional[str] = None
    preferences: dict = {}

@app.post("/v1/chat")
async def chat_endpoint(req: ChatRequest, request: Request, background_tasks: BackgroundTasks, client = Depends(require_api_key)):
    last_msg = req.messages[-1].content if req.messages else ""
    decision, confidence = classify_need_web(last_msg)
    if decision == "STATIC" and confidence > 0.6:
        top_docs = retrieve_topk(last_msg, k=6)
        if top_docs and top_docs[0]["score"] > 0.70:
            result = await choose_model_and_call(req.messages, top_docs, req.model_hint)
            log_usage(client.id, "/v1/chat", "POST", tokens=0, model=result.get('model') if isinstance(result, dict) else None)
            return { "conversation_id": req.conversation_id or f"conv-{int(time.time())}", "reply": result, "source_docs": top_docs, "decision": decision, "confidence": confidence }
    celery_app.send_task("scraper_worker.scrape_and_index_task", args=[last_msg], kwargs={}, queue=SCRAPER_QUEUE)
    await asyncio.sleep(1.2)
    scraped_docs = retrieve_topk(last_msg, k=6)
    if scraped_docs:
        result = await choose_model_and_call(req.messages, scraped_docs, req.model_hint)
        log_usage(client.id, "/v1/chat", "POST", tokens=0, model=result.get('model') if isinstance(result, dict) else None)
        return { "conversation_id": req.conversation_id or f"conv-{int(time.time())}", "reply": result, "source_docs": scraped_docs, "decision": decision, "confidence": confidence }
    result = await choose_model_and_call(req.messages, [], req.model_hint)
    log_usage(client.id, "/v1/chat", "POST", tokens=0, model=result.get('model') if isinstance(result, dict) else None)
    return { "conversation_id": req.conversation_id or f"conv-{int(time.time())}", "reply": result, "source_docs": [], "decision": decision, "confidence": confidence }

@app.websocket("/v1/ws/chat")
async def websocket_chat(ws: WebSocket):
    await ws.accept()
    try:
        qs = dict([p.split("=") for p in ws.scope['query_string'].decode().split("&") if p]) if ws.scope['query_string'] else {}
        api_key = qs.get('api_key')
        from auth import get_client_by_api_key
        client = None
        if api_key:
            client = get_client_by_api_key(api_key)
        if not client:
            await ws.send_json({"error":"missing or invalid api_key"})
            await ws.close()
            return
        while True:
            data = await ws.receive_json()
            last_msg = data["messages"][-1]["content"]
            decision, confidence = classify_need_web(last_msg)
            top_docs = retrieve_topk(last_msg, k=6)
            if decision == "STATIC" and top_docs and top_docs[0]["score"] > 0.7:
                reply = await choose_model_and_call(data["messages"], top_docs, data.get("model_hint"))
                log_usage(client.id, "/v1/ws/chat", "WS", tokens=0, model=None)
                await ws.send_json({ "reply": reply, "source_docs": top_docs, "decision": decision })
                continue
            celery_app.send_task("scraper_worker.scrape_and_index_task", args=[last_msg], queue=SCRAPER_QUEUE)
            await asyncio.sleep(1.0)
            fresh = retrieve_topk(last_msg, k=6)
            if fresh:
                reply = await choose_model_and_call(data["messages"], fresh, data.get("model_hint"))
                log_usage(client.id, "/v1/ws/chat", "WS", tokens=0, model=None)
                await ws.send_json({ "reply": reply, "source_docs": fresh, "decision": "NEED_WEB" })
                continue
            reply = await choose_model_and_call(data["messages"], [], data.get("model_hint"))
            log_usage(client.id, "/v1/ws/chat", "WS", tokens=0, model=None)
            await ws.send_json({ "reply": reply, "source_docs": [], "decision": decision })
    except Exception as e:
        await ws.close()

@app.get("/admin", response_class=HTMLResponse)
def admin_page(admin_key: str = None):
    html = """<!doctype html>
<html>
  <head><meta charset='utf-8'><title>AI Chat Engine Admin</title></head>
  <body>
    <h1>Admin Panel</h1>
    <p>Use the ADMIN_API_KEY to manage clients. Set it in docker-compose as ADMIN_API_KEY.</p>
    <div>
      <h2>Create Client</h2>
      <form id='createForm'>
        Name: <input id='cname' /> <br/>
        Quota per day: <input id='quota' value='1000' /><br/>
        Admin Key: <input id='adminkey' /><br/>
        <button type='button' onclick='createClient()'>Create</button>
      </form>
      <pre id='createOut'></pre>
    </div>
    <div>
      <h2>Stats</h2>
      Admin Key: <input id='adminkey2' /><button onclick='loadStats()'>Load Stats</button>
      <pre id='stats'></pre>
    </div>
    <script>
      async function createClient(){
        const name = document.getElementById('cname').value;
        const quota = parseInt(document.getElementById('quota').value || '1000');
        const adminkey = document.getElementById('adminkey').value;
        const formData = new FormData();
        formData.append('name', name);
        formData.append('quota_per_day', quota);
        formData.append('admin_key', adminkey);
        const res = await fetch('/admin/create_client', {method:'POST', body: formData});
        const j = await res.json();
        document.getElementById('createOut').innerText = JSON.stringify(j, null, 2);
      }
      async function loadStats(){
        const adminkey = document.getElementById('adminkey2').value;
        const res = await fetch('/admin/stats?admin_key=' + encodeURIComponent(adminkey));
        const j = await res.json();
        document.getElementById('stats').innerText = JSON.stringify(j, null, 2);
      }
    </script>
  </body>
</html>"""
    return HTMLResponse(content=html)

@app.get("/admin")
def admin_page():
    return FileResponse("static/admin.html")
  
@app.get("/docs_html")
def docs_html():
    return FileResponse('static/docs.html')
