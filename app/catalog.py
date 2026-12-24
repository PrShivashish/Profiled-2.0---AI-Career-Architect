"""Self-contained matching against the checked-in jobs snapshot."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd

from .main import JobRecommender
from .boards import BOARDS, valid_link


@lru_cache(maxsize=1)
def snapshot():
    path = Path(__file__).resolve().parents[1] / "data" / "linkedin_jobs_india.csv"
    jobs = pd.read_csv(path, encoding="utf-8-sig", keep_default_na=False)
    jobs["id"] = range(1, len(jobs) + 1)
    return JobRecommender(jobs)


def listing_link(value):
    try:
        if any(valid_link(board, value) for board in BOARDS):
            return value
        url = urlsplit(str(value))
        if (url.scheme == "https" and url.hostname in
                {"linkedin.com", "www.linkedin.com", "in.linkedin.com"}
                and not url.username and url.path.startswith("/jobs/")):
            return url.geturl()
    except ValueError:
        pass
    return "#"
