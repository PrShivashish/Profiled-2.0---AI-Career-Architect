<!-- project-guide -->
# Profiled 2.0 · Job matching

[**Open live project**](https://profiled-2-0-ai-career-architect.onrender.com/) · [Project notes](https://prshivashish.github.io/Profiled-2.0---AI-Career-Architect/) · [Browse source](https://github.com/PrShivashish/Profiled-2.0---AI-Career-Architect/tree/main) · [Commit history](https://github.com/PrShivashish/Profiled-2.0---AI-Career-Architect/commits/main/)

Try a fictional résumé. Compare a suggested role with its source listing and check the listing date. The data, matching logic and refresh scripts can be reviewed independently.

<details>
<summary><strong>Follow the implementation</strong></summary>

[ui](./ui) → [app](./app) → [scripts](./scripts) → [tests](./tests)

</details>

<!-- /project-guide -->

---

# Profiled 2.0 | India job matching

[Compare a CV](https://profiled-2-0-ai-career-architect.onrender.com/) | [Catalogue status](https://profiled-2-0-api.onrender.com/catalog) | [Refresh history](https://github.com/PrShivashish/Profiled-2.0---AI-Career-Architect/actions/workflows/daily_scrape.yml)

Profiled compares the skills in a redacted, text-based PDF with vacancies from selected employers recruiting in India. The match score uses literal skills, title and domain signals. It cannot predict a hiring decision. Check the employer's listing before applying. Last seen is the date we observed the opening, not its posting date.

## Daily catalogue

GitHub Actions targets 10 AM IST daily (04:30 UTC). The Daily Job Scraper workflow can also be run manually on main. Scheduled runs may be delayed. Check the last refresh time and the count of successful boards. If GitHub disables scheduling due to inactivity, enable the workflow and run it manually.

The loader reads public [Greenhouse job boards](https://docs.greenhouse.io/job-board.html) listed in app/boards.py. Location matching covers India and selected cities. This is a sample of employers. It does not cover all Indian vacancies. No login, applicant data or LinkedIn scraping is required. The old LinkedIn CSV is strictly an archive.

- The job-data branch persists jobs.sqlite3 and its public jobs.json export in a single commit. Only public listing metadata, extracted skills and tracking fields are stored. Never place CV data or credentials in either file.
- Employer and external job ID identify a vacancy. Successful refreshes update last_seen and keep first_seen. Different job IDs can have the same title. Newer observations break score ties.
- An opening missing from a complete board is hidden immediately. Two missing days retire it from the export. A reappearing ID is restored. Deadlines exclude expired jobs. Missing or incomplete boards do not count as closures.
- Failed sources retain their last observations for up to 72 hours. An empty refresh cannot replace the database. The app flags partial or delayed updates, checks for changes every ten minutes on demand and retries failures after one minute. Network caches may add delay.
- To recover a bad release, restore both files from the same known good job-data revision in a new commit and rerun the workflow. Never replace the branch with main.

## Local development

Use Python 3.11. From the repository root run the following commands in an isolated environment.

```sh
python -m pip install -r requirements.txt pytest
python -m pytest -q tests
python -m streamlit run ui/dashboard.py
python -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```

Run the servers in separate terminals. Both read the published JSON by default. GET /catalog returns the active source and freshness. POST /match accepts cv_text, top_k and an optional domain. Never log request bodies. The dashboard matches on its own server unless the user opts in to forwarding text to the configured HTTPS API_URL ending in /match. Use a redacted PDF up to 4 MB and 12 pages.

The command `python scripts/ingest_data.py` updates an ignored local SQLite database and export. For an independent PostgreSQL copy set DATABASE_URL privately and run `python scripts/ingest_data.py --postgres`. This writes only profiled_jobs. The old linkedin_jobs table is never dropped or overwritten. When the daily source expires, matching pauses but the CV checklist and pasted job description still work. For historical evaluation only, PROFILED_ENABLE_LEGACY_RESULTS=1 enables the API's legacy results. Leave it unset on the public service.

## How to interpret a result

ATS readiness is a transparent heuristic for extracted PDF text. It is not a score from an employer. Nine checks cover contact information, headings, dates, contributions and readability. The optional job description comparison measures distinct recognised skills present in the CV. It cannot determine proficiency, and missing skills may be parsing omissions.

The ranking step ignores broad terms such as communication. It requires two role-specific overlaps or an explicit title skill in a short list. It considers title families, optional target industry, and seniority. Early career mode excludes detected senior titles and experience requirements over two years. This is a heuristic and cannot recognise every form of experience wording. Roles are weighted by inverse skill frequency (80%) and evidence count up to four skills (20%). Scores below 18% are discarded. Equal employer, location and title results collapse to one card. No vacancies are generated. Verify eligibility, location and availability on the linked employer page.
