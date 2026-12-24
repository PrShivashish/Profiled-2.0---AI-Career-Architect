import logging
import os
import time
from threading import Lock
from typing import Optional

from fastapi import FastAPI, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import OperationalError, TimeoutError as PoolTimeout

from .catalog import snapshot
from .current import daily
from .main import JobRecommender

app = FastAPI(title="Profiled API")
log = logging.getLogger(__name__)


class Catalog:
    """Cache job listings, never resumes. Recheck the primary after outages."""

    def __init__(self):
        self._lock = Lock()
        self._engine = None
        self._until = 0.0

    def get(self):
        with self._lock:
            if time.monotonic() >= self._until:
                if not os.environ.get("DATABASE_URL"):
                    self._engine = None
                else:
                    try:
                        self._engine = JobRecommender()
                    except (OperationalError, PoolTimeout):
                        self._engine = None
                        log.warning("Job database unreachable. Serving archived listings.")
                self._until = time.monotonic() + (900 if self._engine is not None else 60)
            if self._engine is None:
                return snapshot(), "archive"
            return self._engine, "database"


catalog = Catalog()


def recommender():
    engine = daily.get()
    return (engine, "daily") if engine is not None else catalog.get()


class MatchRequest(BaseModel):
    cv_text: str = Field(min_length=1, max_length=100000, pattern=r"\S")
    top_k: int = Field(default=5, ge=1, le=50)
    domain: Optional[str] = None  # New optional field to capture user domain choice

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/catalog")
def catalogue():
    engine, source = recommender()
    return {"catalog_source": source, "count": len(engine.jobs),
            **getattr(engine, "freshness", {})}

@app.post("/match")
def match(req: MatchRequest, response: Response):
    engine, source = recommender()
    result = engine.compute(req.cv_text, top_k=req.top_k, domain=req.domain)
    response.headers["Cache-Control"] = "no-store"
    return {**result, "catalog_source": source, "freshness": getattr(engine, "freshness", {})}
