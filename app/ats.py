"""Explainable text readiness. No inferred employer thresholds or keyword-count bonus."""
import re
from .skills import normalize

ACTION = re.compile(r"\b(?:built|developed|maintained|created|designed|delivered|reduced|led|implemented|"
                    r"resolved|managed|supported|automated|tested|increased|improved|trained|launched|"
                    r"analysed|analyzed|reconciled|planned|coordinated|wrote|deployed|optimised|optimized)\b", re.I)


def checklist(text):
    raw = normalize(text)
    def heading(names):
        return bool(re.search(r"(?im)^\s*(?:[•#*-]\s*)?(?:" + names + r")\s*(?:$|:|\||[-–—])", raw))

    phone = re.search(r"(?<!\d)(?:\+?\d{1,3}[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]?\d{3}[ .-]?\d{4}(?!\d)|(?<!\d)(?:\+91[ -]?)?\d{5}[ -]\d{5}(?!\d)", raw)
    evidence = [line for line in raw.splitlines() if ACTION.search(line) and len(line.split()) >= 5]
    checks = [
        ("Email address", 10, bool(re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-zA-Z]{2,}\b", raw))),
        ("Phone number", 5, bool(phone)),
        ("Education heading", 10, heading(r"education(?:al qualifications)?|academic background|academics")),
        ("Skills heading", 10, heading(r"(?:technical |core |key |professional )?skills(?: and tools)?|technologies")),
        ("Projects or experience heading", 15, heading(r"(?:(?:professional|work|relevant|freelance|selected|technical|personal|academic) )?(?:experience|projects|employment|internships)(?: and projects)?")),
        ("Dated work or education", 10, bool(re.search(r"\b(?:19|20)\d{2}\s*[-–—/]\s*(?:present|current|(?:19|20)\d{2})\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(?:19|20)\d{2}\b", raw, re.I))),
        ("A concrete contribution", 15, bool(evidence)),
        ("Scale or outcome in a contribution", 10, any(re.search(r"\b\d+(?:\.\d+)?(?:%|\+?\s+(?:users|hours|minutes|clients|items|jobs|requests|records|projects|rows|teams|reports|people|students|tests|days|applications)\b)", line, re.I) for line in evidence)),
        ("Readable extracted text", 15, len(re.findall(r"\b\w{2,}\b", raw)) >= 60 and raw.count("\ufffd") < 3 and len(raw.splitlines()) >= 4),
    ]
    return [dict(label=label, points=weight, detected=ok) for label, weight, ok in checks]


def ats_score(text):
    return sum(item["points"] for item in checklist(text) if item["detected"]) / 100
