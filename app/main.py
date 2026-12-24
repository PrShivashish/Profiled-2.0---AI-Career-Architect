"""A deterministic evidence filter. Never introduce a vacancy or inferred qualification."""
from collections import Counter
import math
import re
from .ats import checklist
from .skills import canonical, extract, GENERAL
from .boards import VOCAB


FAMILIES = {
    "data": r"data (?:analy\w*|scientist|engineer\w*|science|platform)|machine learning|analytics|business intelligence|insights|ai|ml|applied scientist",
    "software": r"software|sde|sre|site reliability|infrastructure|programmer|devops|backend|back.end|front.end|frontend|developer|full.stack|application engineer|cloud engineer|security engineer|platform engineer|qa engineer|production engineer|technical services engineer|test engineer",
    "core": r"electrical|mechanical|civil|embedded|hardware|semiconductor",
    "finance": r"finance|financial|accounts?|accountant|accounting|treasury|audit|tax|credit|fraud",
    "design": r"design(?:er)?|graphic|ui|ux|creative",
    "science": r"clinical|medical|food|pharma\w*|biotech\w*|healthcare|biolog\w*",
    "business": r"operations|recruit\w*|business|customer|partnerships|sales|marketing|hr|talent|people|product manager|success|commercial|support",
}
INTERESTS = {
    "data": "data analyst|data analytics|data analysis|data scientist|data science|data engineering|machine learning|deep learning|pandas|tableau|powerbi|pytorch|tensorflow|data visualization|business intelligence|statistics|numpy|spark|scikit-learn|airflow",
    "software": "developer|software|programming|web development|engineer|frontend|backend|javascript|typescript|react|java|django|fastapi|nodejs|spring boot|docker|kubernetes|devops|c++|c#|python|postgresql|sql|aws|redis|html|css",
    "business": "product management|project management|recruitment|sales|crm|marketing|customer support|customer success|salesforce|human resources|account management|market research",
    "finance": "accounting|financial analysis|finance|taxation|audit|auditing|risk management|financial modeling",
    "design": "figma|ux|ui|wireframing|user research|graphic design|illustrator|photoshop",
    "core": "hvac|civil|mechanical|electrical|autocad|vlsi|embedded systems",
    "science": "clinical research|food safety|biotechnology|microbiology|healthcare|pharmacovigilance",
}
SENIOR = re.compile(r"\b(senior|sr|principal|staff|lead|director|head|vp|architect|manager|iii|iv|ii)\b", re.I)
EARLY = re.compile(r"\b(?:final.year|fresh(?:er| graduate)|new grad(?:uate)?|entry.level|undergraduate|student|seeking (?:an )?internship)\b", re.I)
NOISE = GENERAL | set("architecture|automation|compliance|mentoring|history|onboarding|training|language|data|analysis|documentation|strategy|process improvement|consulting|operations|analytics|engineering|planning|interviewing|governance|leadership development|coaching|collaboration|time management".split("|"))


def families(title):
    return {k for k, regex in FAMILIES.items() if re.search(r"\b(?:" + regex + r")\b", title, re.I)}


def tokens(raw):
    return {canonical(s.strip().casefold()) for s in str(raw).split(";") if s.strip()} - {"nan", "none"}


class JobRecommender:
    def __init__(self, jobs=None):
        self.skills_vocab = VOCAB
        if jobs is None:
            from .db import load_jobs_df
            jobs = load_jobs_df()
        frame = jobs.copy()
        frame.columns = [c.lower() for c in frame.columns]
        identity = ["board", "external_id"] if "board" in frame else ["title", "company"]
        self.jobs = frame.drop_duplicates(subset=identity).reset_index(drop=True)
        self.index = []
        counts = Counter()
        for row in self.jobs.to_dict("records"):
            required = tokens(row.get("skills_required", "")) - NOISE
            counts.update(required)
            title = str(row["title"])
            self.index.append((row, required, families(title), extract(title, required)))
        self.weights = {k: min(4, 1 + math.log((1 + len(self.index)) / (v + 1))) for k, v in counts.items()}

    def extract_skills(self, text):
        return sorted(extract(text, self.skills_vocab))

    def compute(self, cv_text, top_k=5, domain=None, level="auto", job_description=""):
        checks = checklist(cv_text)
        candidate = set(self.extract_skills(cv_text))
        early = level == "early" or (level == "auto" and bool(EARLY.search(cv_text)))
        target = families(domain or "")
        if domain and domain.casefold() in FAMILIES:
            target = {domain.casefold()}
        headline = (cv_text.splitlines() or [""])[0].split("|")[0].strip()
        explicit = families(headline) if len(headline.split()) <= 5 and ":" not in headline else set()
        interests = {name for name, words in INTERESTS.items()
                     if candidate.intersection(words.split("|"))}
        results = []
        for row, required, group, title_skills in self.index:
            title = str(row["title"])
            experience = int(row.get("experience") or 0)
            if early and ((SENIOR.search(title) and not re.search(r"\b(intern|trainee)\b", title, re.I)) or experience > 2):
                continue
            if explicit and not domain and not explicit.intersection(group):
                continue
            if domain and (not target or not target.intersection(group)):
                continue
            overlap = candidate & required
            if len(overlap) < 2 and not (overlap and title_skills & overlap and len(required) <= 3):
                continue
            if group and interests and group.isdisjoint(interests) and not title_skills & overlap:
                continue
            if not group and not title_skills & overlap and len(overlap) < 3:
                continue
            if group and not any(overlap.intersection(INTERESTS[f].split("|")) for f in group):
                if not title_skills & overlap and len(overlap) < 3:
                    continue
            weight = lambda terms: sum(self.weights[s] for s in sorted(terms))
            coverage = weight(overlap) / weight(required)
            evidence = min(len(overlap) / 4, 1)
            score = (0.8 * coverage + 0.2 * evidence)
            if score < 0.18:
                continue
            results.append({
                "job_id": int(row.get("id", 0)),
                "first_seen": row.get("first_seen", ""),
                "last_seen": row.get("last_seen", ""),
                "experience": experience,
                "title": title, "company": row.get("company", "Unknown"),
                "location": row.get("location", "India"), "url": row.get("url", "#"),
                "fit_score": round(score, 4),
                "overlap_skills": sorted(overlap), "gap_skills": sorted(required - overlap),
                "evidence": {"matched": len(overlap), "listed": len(required),
                             "coverage": round(len(overlap) / len(required), 4)}
            })
        results.sort(key=lambda x: (x["fit_score"], x["evidence"]["matched"], x["first_seen"]), reverse=True)
        unique = {}
        for item in results:
            key = item["company"], item["title"].casefold().strip(), item["location"]
            unique.setdefault(key, item)
        jd = extract(job_description, self.skills_vocab) - NOISE if job_description else set()
        return {"ats_score": sum(c["points"] for c in checks if c["detected"]) / 100,
                "checks": checks, "early_career": early,
                "job_comparison": {"matched": sorted(candidate & jd), "missing": sorted(jd - candidate),
                                   "coverage": round(len(candidate & jd) / len(jd), 4) if jd else None},
                "candidate_skills": sorted(candidate), "top_jobs": list(unique.values())[:top_k]}
