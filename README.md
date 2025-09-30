# AI Chat Engine - Full Starter (Auth + Admin + Docs)

This repository is an expanded developer prototype for an AI Chat Engine with:
- FastAPI REST + WebSocket orchestrator
- Client API Key authentication (with Admin management)
- Admin UI (basic) to create/revoke API keys and monitor stats
- LLM-Judge classification (mock)
- Qdrant vector DB retriever
- Celery scraper worker using Playwright
- Mock model server for local testing
- Docker Compose dev environment (SQLite used for simplicity)

## Run (dev)
1. Ensure Docker & Docker Compose are installed.
2. Build and start services:
   ```bash
   docker-compose up --build
   ```
3. Admin UI: http://localhost:8000/admin (use ADMIN_API_KEY in docker-compose)
4. API endpoints: http://localhost:8000/docs (Swagger) and /v1/chat
~