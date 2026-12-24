from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
import sqlalchemy as sa

from app.api import app
from app.boards import parse_board
from app.catalog import listing_link
from app.current import current_matches, Daily
from scripts.ingest_data import write, jobs

T = datetime(2026, 1, 1, tzinfo=timezone.utc)
DAY = timedelta(days=1)


def vacancy(key):
    return {"id": key, "location": {"name": "Bengaluru, India"},
            "title": "Software Engineer", "absolute_url": f"https://stripe.com/jobs/search?gh_jid={key}",
            "content": "&lt;p&gt;Python, JavaScript, SQL&lt;/p&gt;"}


def board(*keys):
    return {"stripe": parse_board("stripe", {"jobs": [vacancy(k) for k in keys],
                                             "meta": {"total": len(keys)}}, T)}


def test_new_active_closed_reopened_and_missing_board():
    db = sa.create_engine("sqlite://")
    first = write(db, board(1, 2), T)
    later = write(db, board(1, 3), T + DAY)
    active = current_matches(later, T + DAY).jobs
    assert list(active.external_id) == ["3", "1"]
    assert active.iloc[1].id == first["jobs"][0]["id"]
    assert active.iloc[1].first_seen == T.isoformat()
    # A missing board is a failure, not evidence of closure.
    assert write(db, {}, T + DAY)["jobs"] == later["jobs"]
    assert write(db, board(1, 3), T + DAY)["jobs"] == later["jobs"]
    assert len(write(db, board(1, 3), T + 2 * DAY)["jobs"]) == 2
    back = write(db, board(1, 2, 3), T + 3 * DAY)
    assert len(back["jobs"]) == 3
    assert next(j["id"] for j in back["jobs"] if j["external_id"] == "2") == 2
    with db.connect() as conn:
        assert len(conn.execute(sa.select(jobs)).all()) == 3


def test_bad_source_old_listings_and_deadlines():
    raw = vacancy(1)
    payload = {"jobs": [raw], "meta": {"total": 2}}
    with pytest.raises(ValueError):
        parse_board("stripe", payload, T)
    payload["meta"]["total"] = 1
    raw["application_deadline"] = T.isoformat()
    assert not parse_board("stripe", payload, T)
    raw.pop("application_deadline")
    raw["location"]["name"] = "Indiana"
    assert not parse_board("stripe", payload, T)
    assert listing_link("https://stripe.com.example.org/jobs/2") == "#"
    assert listing_link(vacancy(1)["absolute_url"]) != "#"
    doc = write(sa.create_engine("sqlite://"), board(1), T)
    with pytest.raises(ValueError):
        current_matches(doc, T + 3 * DAY)
    doc["jobs"][0]["deadline"] = (T + DAY).isoformat()
    with pytest.raises(ValueError):
        current_matches(doc, T + DAY)


def test_daily_feed_cache_and_api_evidence(monkeypatch):
    now = datetime.now(timezone.utc)
    doc = write(sa.create_engine("sqlite://"), board(1, 2), now)
    cache = Daily()
    monkeypatch.setattr("app.api.daily", cache)
    with patch("app.current.fetch_feed", side_effect=[doc, ValueError("offline")]) as fetch:
        client = TestClient(app)
        assert client.get("/catalog").json()["count"] == 2
        result = client.post("/match", json={"cv_text": "Python SQL"}).json()
        assert result["catalog_source"] == "daily"
        # Same employer, title and city collapse to one card, both IDs remain indexed.
        assert len(result["top_jobs"]) == 1
        assert result["top_jobs"][0]["last_seen"] == now.isoformat()
        fetch.assert_called_once_with()
        cache.until = 0
        assert client.get("/catalog").json()["delayed"] is True
