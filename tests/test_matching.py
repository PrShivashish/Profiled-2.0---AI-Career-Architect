from unittest.mock import patch
from fastapi.testclient import TestClient
import pandas as pd
from app.main import JobRecommender
from app.api import app
from app.skills import extract


def test_punctuation_and_substrings():
    assert extract("C++, C# and .NET. JavaScript, Node.js, Chair.", [
        "c", "c++", "c#", ".net", "java", "node.js", "ai", "r", "js"
    ]) == {"c++", "c#", ".net", "nodejs"}


def test_match_evidence():
    jobs = pd.DataFrame([dict(id=1,title="Python engineer",company="Example",
                              skills_required="python;SQL;SQL")])
    engine = JobRecommender(jobs)
    engine.skills_vocab = ["python", "sql"]
    with patch("app.api.recommender", return_value=(engine, "daily")):
        client = TestClient(app)
        for payload in [{"cv_text":" "},{"cv_text":"Python","top_k":-2}]:
            assert client.post("/match", json=payload).status_code == 422
        job = client.post("/match", json={"cv_text":"Python"}).json()["top_jobs"][0]
        assert job["evidence"] == {"matched":1, "listed":2, "coverage":0.5}
        assert job["gap_skills"] == ["sql"]


def test_archived_catalog_without_database():
    from app.catalog import snapshot
    result = snapshot().compute("Skills: Python, SQL, Java, JavaScript, React", top_k=3)
    assert len(result["top_jobs"]) == 3
    for job in result["top_jobs"]:
        assert job["job_id"] > 0
        assert job["evidence"]["matched"] == len(job["overlap_skills"])


def test_only_link_to_real_listing_hosts():
    from app.catalog import listing_link
    url = "https://in.linkedin.com/jobs/view/example"
    assert listing_link(url) == url
    assert listing_link("http://example.invalid/") == "#"
    assert listing_link(None) == "#"



def test_configured_outage_is_labelled_and_database_recovers(monkeypatch):
    from app import api
    monkeypatch.setenv("PROFILED_ENABLE_LEGACY_RESULTS", "1")
    monkeypatch.setattr(api.daily, "get", lambda: None)
    from sqlalchemy.exc import OperationalError
    from types import SimpleNamespace

    monkeypatch.setenv("DATABASE_URL", "postgresql://example.invalid/demo")
    monkeypatch.setattr(api, "catalog", api.Catalog())
    clock = SimpleNamespace(monotonic=lambda: 100.0)
    monkeypatch.setattr(api, "time", clock)
    online = JobRecommender(pd.DataFrame([dict(id=5, title="Python dev",
                            company="Example", skills_required="python;sql")]))
    failure = OperationalError(None, None, Exception("private database error"))
    client = TestClient(app)
    with patch("app.api.JobRecommender", side_effect=[failure, online]) as loader:
        for skill in ["Python", "SQL"]:
            result = client.post("/match", json={"cv_text": skill})
            assert result.status_code == 200
            assert result.headers["Cache-Control"] == "no-store"
            assert result.json()["catalog_source"] == "archive"
            assert "private database error" not in result.text
            assert skill.lower() in result.json()["candidate_skills"]
        assert loader.call_count == 1
        clock.monotonic = lambda: 161.0
        result = client.post("/match", json={"cv_text": "Python SQL"})
        assert result.json()["catalog_source"] == "database"
        assert result.json()["top_jobs"][0]["company"] == "Example"


def test_missing_dsn_uses_labelled_snapshot(monkeypatch):
    from app import api
    monkeypatch.setenv("PROFILED_ENABLE_LEGACY_RESULTS", "1")
    monkeypatch.setattr(api.daily, "get", lambda: None)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(api, "catalog", api.Catalog())
    result = TestClient(app).post("/match", json={"cv_text": "Python SQL"})
    assert result.status_code == 200
    assert result.json()["catalog_source"] == "archive"
    assert result.json()["top_jobs"]
