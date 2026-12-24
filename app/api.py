from fastapi import FastAPI
from pydantic import BaseModel, Field
from typing import Optional
from .main import JobRecommender

app = FastAPI(title="Profiled API")
from functools import lru_cache


@lru_cache(maxsize=1)
def recommender():
    return JobRecommender()

class MatchRequest(BaseModel):
    cv_text: str = Field(min_length=1, max_length=100000, pattern=r"\S")
    top_k: int = Field(default=5, ge=1, le=50)
    domain: Optional[str] = None  # New optional field to capture user domain choice

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/match")
def match(req: MatchRequest):
    # Pass the domain to the compute engine in main.py
    return recommender().compute(req.cv_text, top_k=req.top_k, domain=req.domain)