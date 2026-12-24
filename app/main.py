import re
import pandas as pd
from typing import List, Dict
from pathlib import Path
from .skills import extract
from .ats import ats_score

SKILL_PATH = Path(__file__).resolve().parents[1] / "data/skills_dict.txt"

GENERIC_SOFT_SKILLS = {"communication", "problem solving", "testing", "design", "languages", "leadership", "management", "teamwork", "research", "writing", "analytical"}

class JobRecommender:
    def __init__(self, jobs=None):
        print("Loading skills dictionary...")
        self.skills_vocab = self._load_skills()

        if jobs is None:
            print("Loading jobs from PostgreSQL...")
            from .db import load_jobs_df
            jobs = load_jobs_df()
        self.jobs = jobs.copy()
        # Normalize columns first
        self.jobs.columns = [c.lower() for c in self.jobs.columns]
        # Different openings may share a title and company.
        identity = ["board", "external_id"] if "board" in self.jobs else ["title", "company"]
        self.jobs = self.jobs.drop_duplicates(subset=identity).reset_index(drop=True)
        print(f"Loaded {len(self.jobs)} jobs.")

    def _load_skills(self):
        try:
            with open(SKILL_PATH, "r", encoding="utf-8") as f:
                return [s.strip().lower() for s in f if s.strip()]
        except Exception as e:
            print(f"Error loading skills: {e}")
            return []

    def extract_skills(self, text: str) -> List[str]:
        return sorted(extract(text, self.skills_vocab))

    def compute_match_score(self, cv_text, candidate_skills, job_row, user_domain=None):
        # 1. SKILL SCORE
        raw = job_row.get("skills_required")
        skills_str = "" if pd.isna(raw) else str(raw)
        job_skills = [s.strip().lower() for s in skills_str.split(";") if s.strip()]
        
        set_c = set(candidate_skills)
        set_j = set(job_skills)
        overlap = set_c & set_j
        gap = set_j - set_c
        
        # Enforce a minimum complexity (baseline of 6 skills)
        # This prevents jobs with 1 generic skill from scoring 100%
        base_denom = max(len(set_j), 6)
        
        # Apply weights: technical skills are worth more than soft skills
        weighted_overlap = sum(0.2 if s in GENERIC_SOFT_SKILLS else 1.0 for s in overlap)
        
        skill_score = weighted_overlap / base_denom if base_denom > 0 else 0.0

        # 2. TITLE MATCH
        title = str(job_row.get("title", "")).lower()
        
        # 3. DOMAIN ENFORCEMENT (THE FIX)
        domain_score = 0.0
        
        if user_domain:
            user_domain = user_domain.lower()
            
            # A. HARD REJECT LOGIC (Anti-False Positive)
            # If user wants Food/Bio, reject tech keywords immediately
            if "food" in user_domain or "bio" in user_domain:
                tech_keywords = ["data scientist", "software", "full stack", "react", "python", "java developer", "ai engineer"]
                if any(k in title for k in tech_keywords):
                    return -1.0, [], [] # Kill this match immediately
            
            # If user wants Core Engineering, reject IT keywords
            if "civil" in user_domain or "mechanical" in user_domain or "electrical" in user_domain:
                it_keywords = ["software", "web", "frontend", "backend", "data", "cloud"]
                if any(k in title for k in it_keywords):
                    return -1.0, [], [] # Kill match

            # B. POSITIVE BOOSTING
            # Check if any word from the selected domain matches the job title
            # e.g. User: "Food Technologist", Job: "Food Safety Officer" -> Match on "Food"
            domain_keywords = user_domain.split()
            matches = sum(1 for k in domain_keywords if k in title)
            
            if matches > 0:
                domain_score = 1.0 # High boost for relevant title matches
            elif "technologist" in title and "food" in user_domain: # Specific override
                domain_score = 1.0

        else:
            # No domain selected: score domain relevance by how many candidate skills
            # appear in the job title — avoids false matches on raw CV text words
            # e.g. a title "Data Scientist" matches skills "python", "machine learning"
            generic_words = {"senior", "junior", "lead", "manager", "associate", "intern", "the", "and"}
            title_words = [w for w in re.split(r'\W+', title) if w and w not in generic_words and len(w) > 2]

            # Check how many candidate skills are mentioned in the title (direct relevance)
            # Use regex boundaries to prevent "c" matching "active wear" or "design" matching "designer"
            title_skill_hits = 0
            for skill in candidate_skills:
                if extract(title, [skill]):
                    title_skill_hits += 1

            # Also check if any title word appears in candidate skills (broader match)
            title_word_hits = sum(1 for w in title_words if w in set(candidate_skills))

            if title_skill_hits > 0:
                domain_score = min(1.0, title_skill_hits * 0.5)  # Strong signal
            elif title_word_hits > 0:
                domain_score = min(0.6, title_word_hits * 0.3)   # Moderate signal
            else:
                domain_score = 0.0  # No title-skill alignment

        # 4. FINAL WEIGHTED SCORE
        # Skills are primary (60%), Domain/title alignment is secondary (40%)
        # This ensures candidates with strong skill profiles get ranked correctly
        final_score = (skill_score * 0.6) + (domain_score * 0.4)

        return final_score, sorted(list(overlap)), sorted(list(gap))

    def compute(self, cv_text: str, top_k: int = 5, domain: str = None) -> Dict:
        ats = ats_score(cv_text)
        candidate_skills = self.extract_skills(cv_text)

        results = []
        for _, row in self.jobs.iterrows():
            score, overlap, gap = self.compute_match_score(cv_text, candidate_skills, row, domain)
            
            # Filter out garbage/rejected matches
            # Require at least some skill overlap OR a minimum score threshold
            if score > 0.05 and (len(overlap) > 0 or score > 0.15):
                results.append({
                    "job_id": int(row.get("id", 0)),
                    "first_seen": row.get("first_seen", ""),
                    "last_seen": row.get("last_seen", ""),
                    "title": row.get("title", "Unknown Role"),
                    "company": row.get("company", "Unknown Company"),
                    "location": row.get("location", "India"),
                    "url": row.get("url", "#"),
                    "fit_score": score,
                    "overlap_skills": overlap,
                    "gap_skills": gap,
                    "evidence": {
                        "matched": len(overlap),
                        "listed": len(overlap) + len(gap),
                        "coverage": round(len(overlap) / (len(overlap) + len(gap)), 4)
                                    if overlap or gap else None,
                    }
                })

        top_jobs = sorted(results, key=lambda x: x["fit_score"], reverse=True)[:top_k]

        return {
            "ats_score": ats,
            "candidate_skills": candidate_skills,
            "top_jobs": top_jobs,
        }
