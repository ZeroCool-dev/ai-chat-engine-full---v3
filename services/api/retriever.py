from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
from sentence_transformers import SentenceTransformer
import os, math, time

QDRANT_URL = os.getenv("QDRANT_URL","http://localhost:6333")
COLLECTION = "web_docs"
qdrant = QdrantClient(url=QDRANT_URL)
EMBED = SentenceTransformer("paraphrase-multilingual-mpnet-base-v2")

def retrieve_topk(query: str, k=6):
    vec = EMBED.encode([query])[0].tolist()
    try:
        hits = qdrant.search(collection_name=COLLECTION, query_vector=vec, limit=k, with_payload=True)
    except Exception:
        return []
    now = int(time.time())
    scored = []
    for h in hits:
        payload = h.payload
        crawl_ts = payload.get("crawl_ts", 0)
        age = max(1, now - crawl_ts)
        freshness = 1.0 / math.log(age + 2)
        combined = h.score * 0.7 + freshness * 0.3
        scored.append({ "score": combined, "url": payload.get("url"), "title": payload.get("title"), "excerpt": payload.get("text")[:400], "crawl_ts": crawl_ts, "chunk_id": h.id })
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored
