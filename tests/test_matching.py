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
