from sqlmodel import SQLModel, Field, create_engine, Session, select
from datetime import datetime
from typing import Optional, List
import json

class Client(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    api_key_hash: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    revoked: bool = False
    quota_per_day: Optional[int] = None
    usage_today: int = 0
    # NEW fields:
    quota_per_minute: Optional[int] = 60      # requests/min default
    burst: Optional[int] = 20                 # burst tokens
    ip_whitelist: Optional[str] = None        # JSON list of allowed IPs/CIDRs, null = allow all

class UsageLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: Optional[int] = None
    path: str = ""
    method: str = ""
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    tokens_used: Optional[int] = 0
    model: Optional[str] = None
    
class ModelEntry(SQLModel, table=True):
    """
    Admin-managed model metadata.
    - name: logical name (e.g., sailor-7b)
    - source_url: where to download from (HF link, direct archive)
    - installed: whether files exist on disk
    - enabled: whether model should be available for routing
    - local_path: disk path if installed
    - size_bytes: optional
    - meta_json: arbitrary JSON metadata (tokenizer, format, framework)
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    version: Optional[str] = None
    source_url: Optional[str] = None
    installed: bool = False
    enabled: bool = False
    local_path: Optional[str] = None
    size_bytes: Optional[int] = None
    meta_json: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

def init_db(database_url: str):
    engine = create_engine(database_url, echo=False)
    SQLModel.metadata.create_all(engine)
    return engine
