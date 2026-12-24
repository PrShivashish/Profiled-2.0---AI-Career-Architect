from datetime import datetime, timezone
import pandas as pd
from fastapi.testclient import TestClient
from app.api import app
from app.ats import ats_score
from app.boards import parse_board
from app.main import JobRecommender


def catalogue():
    return JobRecommender(pd.DataFrame([
        dict(id=i, title=title, skills_required=skills, company="Test", experience=years)
        for i, (title, skills, years) in enumerate([
            ("Senior Software Engineer", "python;postgresql", 0),
            ("Software Engineer", "python;sql;java", 1),
            ("Data Analyst", "sql;tableau;python", 0),
            ("Software Developer", "python;sql", 5),
            ("Sales Manager", "leadership;communication", 0),
        ], start=1)]))


def test_no_invented_matches():
    engine = catalogue()
    assert not engine.compute("Baking cakes", domain="software")["top_jobs"]
    assert not engine.compute("Leadership Communication")["top_jobs"]
    assert not engine.compute("No experience with Python. SQL.")["top_jobs"]
    assert not engine.compute("JavaScript, SQL")["top_jobs"]
    assert not engine.compute("Python SQL", domain="finance")["top_jobs"]


def test_seniority_and_domain():
    result = catalogue().compute("Final year student with Python, SQL, PostgreSQL", domain="software")
    assert result["early_career"]
    assert [j["job_id"] for j in result["top_jobs"]] == [2]
    assert result["top_jobs"][0]["gap_skills"] == ["java"]
    result = catalogue().compute("Data Analyst | Tableau SQL Python")
    assert [j["job_id"] for j in result["top_jobs"]] == [3]


def test_comparison_aliases_and_keyword_repetition():
    result = catalogue().compute("Skills: Postgres, Node.js and SQL", job_description="SQL NodeJS PostgreSQL Java AWS")
    assert result["job_comparison"] == {"matched": ["nodejs", "postgresql", "sql"],
                                        "missing": ["aws", "java"], "coverage": 0.6}
    assert ats_score("Python 2027 " * 1000) == 0
    assert ats_score("Education: B.Tech\nSkills: SQL\nProjects:\nBuilt a database for 20 clients") > 0
    assert catalogue().compute("Python", job_description="Good communicator")["job_comparison"]["coverage"] is None


def test_feed_excludes_company_intro_and_legal_footer():
    item = {"id": 13, "title": "Python engineer", "absolute_url": "https://stripe.com/jobs/13",
            "location": {"name": "Pune"}, "content": "<p>Our platform uses AWS and Oracle.</p>"
            "<h3>Requirements</h3><p>4+ years of experience with SQL and Python</p>"
            "<h3>Benefits</h3><p>Free Java courses</p>"}
    job = parse_board("stripe", {"jobs": [item], "meta": {"total": 1}},
                      datetime.now(timezone.utc))["13"]
    assert job["skills_required"] == "python;sql"
    assert job["experience"] == 4


def test_current_service_never_promotes_archived_vacancies(monkeypatch):
    from app import api
    monkeypatch.delenv("PROFILED_ENABLE_LEGACY_RESULTS", raising=False)
    monkeypatch.setattr(api, "recommender", lambda: (catalogue(), "archive"))
    data = TestClient(app).post("/match", json={"cv_text": "Python SQL Java"}).json()
    assert not data["top_jobs"] and data["checks"]


def test_bad_request_does_not_echo_payload():
    r = TestClient(app).post("/match", json={"cv_text": "personal" * 20000})
    assert r.status_code == 422
    assert "personal" not in r.text
    assert r.headers["cache-control"] == "no-store"
