import os, time, hashlib
from celery import Celery
from playwright.sync_api import sync_playwright
from readability import Document
from bs4 import BeautifulSoup
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
import validators

REDIS_URL = os.getenv("REDIS_URL","redis://localhost:6379/0")
QDRANT_URL = os.getenv("QDRANT_URL","http://localhost:6333")
celery_app = Celery("scraper_worker", broker=REDIS_URL, backend=REDIS_URL)
qdrant = QdrantClient(url=QDRANT_URL)
EMBED = SentenceTransformer("paraphrase-multilingual-mpnet-base-v2")
COLLECTION = "web_docs"

def fetch_render_html(url, timeout=20):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(url, timeout=timeout*1000)
        page.wait_for_load_state("networkidle")
        html = page.content()
        browser.close()
    return html

def extract_text(html):
    doc = Document(html)
    summary = doc.summary()
    soup = BeautifulSoup(summary, "html.parser")
    text = soup.get_text(separator="\n").strip()
    title = doc.short_title()
    return title, text

def chunk_text(text, chunk_size=1200, overlap=200):
    chunks = []
    i = 0
    L = len(text)
    while i < L:
        end = min(L, i + chunk_size)
        chunks.append(text[i:end])
        i = end - overlap
    return chunks

def ensure_collection():
    try:
        qdrant.get_collection(collection_name=COLLECTION)
    except Exception:
        qdrant.create_collection(collection_name=COLLECTION, vectors_config=qmodels.VectorParams(size=768, distance=qmodels.Distance.COSINE))

@celery_app.task(name="scraper_worker.scrape_and_index_task", bind=True)
def scrape_and_index_task(self, query_or_url: str):
    ensure_collection()
    candidates = []
    if validators.url(query_or_url):
        candidates = [query_or_url]
    else:
        return {"status":"no-url"}
    for url in candidates:
        try:
            html = fetch_render_html(url)
            title, text = extract_text(html)
            if len(text) < 200:
                continue
            chunks = chunk_text(text)
            vectors = EMBED.encode(chunks, show_progress_bar=False)
            now = int(time.time())
            doc_id = hashlib.sha256(url.encode()).hexdigest()
            points = []
            for i,(chunk,vec) in enumerate(zip(chunks,vectors)):
                pid = f"{doc_id}:{i}"
                payload = {"url": url, "title": title, "crawl_ts": now, "text": chunk}
                points.append(qmodels.PointStruct(id=pid, vector=vec.tolist(), payload=payload))
            qdrant.upsert(collection_name=COLLECTION, points=points)
        except Exception as e:
            print("Failed to index", url, e)
    return {"status":"ok"}
