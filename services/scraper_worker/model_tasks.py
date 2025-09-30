# services/scraper_worker/model_tasks.py
import os, shutil, requests, tarfile, zipfile, hashlib, time
from celery import Celery
from sqlmodel import Session
from services.api.models import init_db, ModelEntry  # adjust import path depending on package layout
from qdrant_client import QdrantClient

REDIS_URL = os.getenv("REDIS_URL","redis://localhost:6379/0")
celery_app = Celery("model_tasks", broker=REDIS_URL, backend=REDIS_URL)
DATABASE_URL = os.getenv("DATABASE_URL","sqlite:///./data/app.db")
engine = init_db(DATABASE_URL)

celery_app = Celery(
    "worker",
    broker="redis://redis:6379/0",
    backend="redis://redis:6379/0",
)

MODEL_STORE_DIR = os.getenv("MODEL_STORE_DIR","/models")

@celery_app.task(name="models.download_and_install")
def download_and_install(model_id: int):
    with Session(engine) as session:
        model = session.get(ModelEntry, model_id)
        if not model:
            return {"status":"missing"}
        if not model.source_url:
            return {"status":"no-source"}
        os.makedirs(MODEL_STORE_DIR, exist_ok=True)
        dest_dir = os.path.join(MODEL_STORE_DIR, model.name)
        tmp_path = dest_dir + ".tmp"
        # remove any previous tmp
        if os.path.exists(tmp_path):
            shutil.rmtree(tmp_path)
        os.makedirs(tmp_path, exist_ok=True)
        # simple download (for demo). For HF repo, use huggingface_hub snapshot_download or git-lfs
        local_filename = os.path.join(tmp_path, os.path.basename(model.source_url))
        try:
            r = requests.get(model.source_url, stream=True, timeout=60)
            r.raise_for_status()
            with open(local_filename, "wb") as f:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            # if archive -> extract
            if tarfile.is_tarfile(local_filename):
                with tarfile.open(local_filename, "r:*") as tar:
                    tar.extractall(path=tmp_path)
            elif zipfile.is_zipfile(local_filename):
                with zipfile.ZipFile(local_filename) as zf:
                    zf.extractall(tmp_path)
            # finalize: move tmp to final path (atomic-ish)
            if os.path.exists(dest_dir):
                shutil.rmtree(dest_dir)
            shutil.move(tmp_path, dest_dir)
            # update DB entry
            model.local_path = dest_dir
            model.installed = True
            session.add(model); session.commit()
            return {"status":"ok", "path": dest_dir}
        except Exception as e:
            # cleanup
            if os.path.exists(tmp_path):
                shutil.rmtree(tmp_path)
            return {"status":"error", "error": str(e)}
