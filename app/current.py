"""Shared daily catalogue. Feed requests contain no CV text."""
from datetime import datetime, timedelta, timezone
from threading import Lock
import json
import time

import requests
import pandas as pd

from .boards import BOARDS, timestamp, valid_link
from .main import JobRecommender

FEED = ("https://raw.githubusercontent.com/PrShivashish/"
        "Profiled-2.0---AI-Career-Architect/job-data/jobs.json")


def fetch_feed():
    with requests.get(FEED, timeout=(4, 10), stream=True, allow_redirects=False) as response:
        response.raise_for_status()
        raw = bytearray()
        for chunk in response.iter_content(65536):
            raw.extend(chunk)
            if len(raw) > 8_000_000:
                raise ValueError("oversized catalogue")
        return json.loads(raw)


def current_matches(doc, now):
    updated = timestamp(doc["updated"])
    age = now - updated
    if not -timedelta(minutes=15) <= age < timedelta(days=3):
        raise ValueError("stale catalogue")
    seen = set()
    rows = []
    for job in doc["jobs"]:
        board = job["board"]
        key = (board, job["external_id"])
        if (key in seen or not valid_link(board, job["url"]) or
                job["company"] != BOARDS[board][0] or type(job["id"]) is not int or
                not all(isinstance(job[k], str) for k in ("title", "location", "skills_required"))):
            raise ValueError("invalid catalogue row")
        seen.add(key)
        if (job["misses"] or now - timestamp(job["last_seen"]) >= timedelta(days=3)
                or (job["deadline"] and timestamp(job["deadline"]) <= now)):
            continue
        rows.append(job)
    if not rows:
        raise ValueError("no current openings")
    engine = JobRecommender(pd.DataFrame(rows))
    engine.freshness = dict(updated=updated.isoformat(), count=len(rows),
                            checked=len(doc["checked"]), total=len(BOARDS),
                            delayed=age > timedelta(hours=36))
    return engine


class Daily:
    def __init__(self):
        self.lock = Lock()
        self.until = 0
        self.previous = self.engine = None

    def get(self):
        with self.lock:
            if time.monotonic() < self.until:
                return self.engine
            now = datetime.now(timezone.utc)
            try:
                doc = fetch_feed()
                self.engine = current_matches(doc, now)
                self.previous = doc
                self.until = time.monotonic() + 600
            except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
                self.engine = None
                if self.previous:
                    try:
                        self.engine = current_matches(self.previous, now)
                        self.engine.freshness["delayed"] = True
                    except ValueError:
                        self.previous = None
                self.until = time.monotonic() + 60
            return self.engine


daily = Daily()
