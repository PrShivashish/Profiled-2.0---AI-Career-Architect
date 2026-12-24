from unittest.mock import patch
from fastapi.testclient import TestClient
import pandas as pd
from app.main import JobRecommender
from app.api import app
from app.skills import extract


def test_punctuation_and_substrings():
    assert extract("C++, C# and .NET. JavaScript, Node.js, Chair.", [
        "c", "c++", "c#", ".net", "java", "node.js", "ai", "r", "js"
    ]) == {"c++", "c#", ".net", "node.js"}


def test_match_evidence():
    jobs = pd.DataFrame([dict(id=1,title="Python engineer",company="Example",
                              skills_required="python;SQL;SQL")])
    engine = JobRecommender(jobs)
    engine.skills_vocab = ["python", "sql"]
    with patch("app.api.recommender", return_value=engine):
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
