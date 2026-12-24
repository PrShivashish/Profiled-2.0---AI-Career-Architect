"""Shared extraction rules for listings and CVs."""
from functools import lru_cache
import re
import unicodedata

ALIASES = {
    "node.js": "nodejs", "node js": "nodejs", "react.js": "react", "reactjs": "react",
    "express.js": "expressjs", "rest apis": "rest api", "restful api": "rest api",
    "restful apis": "rest api", "postgres": "postgresql", "k8s": "kubernetes",
    "amazon web services": "aws", "google cloud platform": "gcp", "google cloud": "gcp",
    "power bi": "powerbi", "sklearn": "scikit-learn", "nlp": "natural language processing",
    "llms": "llm", "large language models": "llm", "ms excel": "excel",
    "microsoft excel": "excel", "ml": "machine learning", "golang": "go",
}
EXTRA = {"c#", ".net", "next.js", "salesforce", "excel", "go", "data analysis",
         "product management", "customer success", "financial analysis", "customer support",
         "account management", "customer service", "data analytics", "talent acquisition",
         "stakeholder management", "user stories", "manual testing", "b2b", "saas"}
# These matches alone are inadequate evidence of a role-specific skill.
GENERAL = set("""communication|teamwork|leadership|problem solving|critical thinking|presentation skills|research skills|writing skills|testing|design|languages|management|research|team|security|privacy|agile|scrum|kanban|cloud|ai|project management|sales|saas|b2b|git|github|gitlab|version control|linux|http|api|monitoring|logging|scalability|networking|r|c|go|html|css|jira|confluence|excel|stakeholder management|attention to detail|training|english|strategy|support|marketing|business|customer service""".split("|"))


@lru_cache(maxsize=8192)
def pattern(skill):
    return re.compile(r"(?<![\w+#.])" + re.escape(skill) + r"(?![\w+#]|\.\w)")


def normalize(text):
    return unicodedata.normalize("NFKC", text).replace("\u00ad", "").replace("\u2011", "-")


def canonical(skill):
    return ALIASES.get(skill, skill)


def extract(text, vocabulary):
    original = normalize(text)
    normal = original.casefold()
    found = set()
    for term in vocabulary:
        term = term.casefold().strip()
        if not term:
            continue
        for hit in pattern(term).finditer(normal):
            if term in ("go", "r", "c") and original[hit.start():hit.end()] not in ("Go", "R", "C"):
                continue
            if term == "go" and normal[hit.end():].startswith(("-to-", " to ", " beyond")):
                continue
            if re.search(r"\b(?:no(?: experience (?:in|with))?|without|never used|not familiar with|learning to use)\s*$",
                         normal[max(0, hit.start()-42):hit.start()]):
                continue
            found.add(canonical(term))
            break
    return found
