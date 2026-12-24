import logging
import os
import time
from threading import Lock
from typing import Optional, Literal

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from sqlalchemy.exc import OperationalError, TimeoutError as PoolTimeout

from .catalog import snapshot
from .current import daily
from .main import JobRecommender

app = FastAPI(title="Profiled API")
log = logging.getLogger(__name__)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse(status_code=422, content={"detail": "Invalid matching request"},
                        headers={"Cache-Control": "no-store"})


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
    domain: Optional[str] = Field(default=None, max_length=120)
    level: Literal["auto", "early", "all"] = "auto"
    job_description: str = Field(default="", max_length=20000)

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
    result = engine.compute(req.cv_text, top_k=req.top_k, domain=req.domain, level=req.level, job_description=req.job_description)
    if source != "daily" and os.getenv("PROFILED_ENABLE_LEGACY_RESULTS") != "1":
        result["top_jobs"] = []
    response.headers["Cache-Control"] = "no-store"
    return {**result, "catalog_source": source, "freshness": getattr(engine, "freshness", {})}
