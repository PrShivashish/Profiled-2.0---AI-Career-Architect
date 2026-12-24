"""Public employer job boards. Never fetch URLs supplied by a listing."""
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from .skills import extract, EXTRA, ALIASES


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


VOCAB = set(VOCAB) | EXTRA | set(ALIASES)
START = re.compile(r"^(?:about (?:the|this) role|what you(?: will|.ll)? (?:do|bring|need)|what we.re looking for|your (?:role|responsibilities|impact)|requirements|qualifications|responsibilities|minimum requirements|the role|skills required|who you are|what you'll be doing|job description|position overview|in this role)\b", re.I)
END = re.compile(r"^(?:about (?:us|mongodb|okta|zscaler|the company)|equal opportunity|benefits|our benefits|what we offer|why join|perks|pay and benefits|our commitment to|compensation|diversity|privacy notice|applicant privacy|accommodations|life at|more about)\b", re.I)


def role_text(html):
    soup = BeautifulSoup(unescape(html), "html.parser")
    for el in soup(["style", "script"]):
        el.decompose()
    parts = [el.get_text(" ", strip=True) for el in soup.find_all(
        ["h1", "h2", "h3", "h4", "h5", "p", "li"]) if el.find_parent("li") is None]
    if not parts:
        return soup.get_text(" ", strip=True)[:30000]
    start = next((i for i, part in enumerate(parts) if START.search(part)), None)
    if start is None:
        start = 0
        parts = [p for p in parts if not re.search(
            r"(?i)our mission|we are an equal|is a (?:global|leading)|founded in|million (?:users|customers)|our platform|our customers|our products|join us|recruiting process|reasonable accommodation|our hiring process|discrimination|privacy policy", p)]
    selected = []
    for part in parts[start:]:
        if selected and END.search(part):
            break
        if not END.search(part):
            selected.append(part)
    return "\n".join(selected)[:30000]


def years(text):
    minima = re.findall(r"(?i)\b(\d{1,2})(?:\s*[-\u2013]\s*\d{1,2})?\+?\s+(?:years?|yrs?)\s+(?:of\s+)?(?:(?:relevant|professional|prior|work|industry|hands.on|software development)\s+){0,2}experience\b", text)
    return min(map(int, minima), default=0)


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
        text = role_text(item["content"] or "")
        skills = extract(title + "\n" + text, VOCAB)
        skills.discard(BOARDS[board][0].lower())
        result[key] = dict(title=title, company=BOARDS[board][0], location=location,
                           url=url, skills_required=";".join(sorted(skills)),
                           experience=years(text), deadline=item.get("application_deadline") or "")
    return result
