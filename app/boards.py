"""Public employer job boards. Never fetch URLs supplied by a listing."""
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from .skills import extract


BOARDS = {
    "groww": ("Groww", "job-boards.eu.greenhouse.io"),
    "hackerrank": ("HackerRank", "job-boards.greenhouse.io"),
    "okta": ("Okta", "www.okta.com"),
    "mongodb": ("MongoDB", "www.mongodb.com"),
    "stripe": ("Stripe", "stripe.com"),
    "gitlab": ("GitLab", "job-boards.greenhouse.io"),
    "twilio": ("Twilio", "job-boards.greenhouse.io"),
    "coinbase": ("Coinbase", "www.coinbase.com"),
    "rubrik": ("Rubrik", "www.rubrik.com"),
    "zscaler": ("Zscaler", "job-boards.greenhouse.io"),
    "newrelic": ("New Relic", "job-boards.greenhouse.io"),
}
INDIA = re.compile(
    r"\b(india|bengaluru|bangalore|gurgaon|noida|pune|hyderabad|chennai|mumbai|"
    r"gurugram|delhi|kolkata|ahmedabad|kochi|bhubaneswar|chandigarh|jaipur)\b", re.I)
VOCAB = (Path(__file__).resolve().parents[1] / "data" / "skills_dict.txt").read_text(
    encoding="utf-8-sig").lower().splitlines()


def valid_link(board, value):
    if board not in BOARDS or not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        parsed = urlsplit(value)
        return (parsed.scheme == "https" and parsed.netloc == BOARDS[board][1]
                and parsed.path.startswith("/") and not re.search(r"[\s\\]", value))
    except ValueError:
        return False


def timestamp(raw):
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("missing timezone")
    return dt.astimezone(timezone.utc)


def parse_board(board, payload, now):
    records = payload["jobs"]
    if not isinstance(records, list) or not records or len(records) != payload["meta"]["total"]:
        raise ValueError("incomplete board")
    result = {}
    for item in records:
        location = item["location"]["name"].strip()
        if not INDIA.search(location):
            continue
        if item.get("application_deadline") and timestamp(item["application_deadline"]) <= now:
            continue
        key = str(int(item["id"]))
        url = item["absolute_url"]
        title = unescape(item["title"]).strip()
        if not title or not valid_link(board, url) or key in result:
            raise ValueError("inconsistent board")
        text = BeautifulSoup(unescape(item["content"] or ""), "html.parser").get_text(" ", strip=True)
        result[key] = dict(title=title, company=BOARDS[board][0], location=location,
                           url=url, skills_required=";".join(sorted(extract(title + " " + text, VOCAB))),
                           deadline=item.get("application_deadline") or "")
    return result
