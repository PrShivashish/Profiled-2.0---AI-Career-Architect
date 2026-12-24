"""Refresh public vacancies by employer and job ID. No access to CVs or legacy tables."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import argparse
import json
import os
import sys

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import sqlalchemy as sa

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.boards import BOARDS, parse_board, timestamp


metadata = sa.MetaData()
jobs = sa.Table(
    "profiled_jobs", metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("board", sa.String, nullable=False),
    sa.Column("external_id", sa.String, nullable=False),
    *(sa.Column(field, sa.Text, nullable=False) for field in
      ("title", "company", "location", "url", "skills_required", "deadline",
       "first_seen", "last_seen")),
    sa.Column("experience", sa.Integer, nullable=False, server_default="0"),
    sa.Column("misses", sa.Integer, nullable=False),
    sa.Column("last_missing_day", sa.String),
    sa.UniqueConstraint("board", "external_id"),
)


def refresh(conn, boards, now):
    stamp = now.isoformat()
    day = stamp[:10]
    counts = dict(added=0, confirmed=0, missing=0)
    for board, listings in boards.items():
        old = {row.external_id: row for row in conn.execute(
            sa.select(jobs).where(jobs.c.board == board))}
        for key, record in listings.items():
            values = dict(**record, last_seen=stamp, misses=0, last_missing_day=None)
            if key in old:
                row = old.pop(key)
                conn.execute(jobs.update().where(jobs.c.id == row.id).values(**values))
                counts["confirmed"] += 1
            else:
                conn.execute(jobs.insert().values(board=board, external_id=key,
                                                 first_seen=stamp, **values))
                counts["added"] += 1
        for row in old.values():
            if row.misses < 2 and row.last_missing_day != day:
                conn.execute(jobs.update().where(jobs.c.id == row.id).values(
                    misses=row.misses + 1, last_missing_day=day))
                counts["missing"] += 1
    return counts


def publishable(conn, now):
    rows = conn.execute(sa.select(jobs).where(jobs.c.misses < 2).order_by(
        jobs.c.first_seen.desc(), jobs.c.id))
    return [dict(row._mapping) for row in rows
            if now - timestamp(row.last_seen) < timedelta(days=3)
            and (not row.deadline or timestamp(row.deadline) > now)]


def collect(now):
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=Retry(
        total=2, backoff_factor=1, status_forcelist=[429, 502, 503, 504])))
    good = {}
    for board in BOARDS:
        try:
            res = session.get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
                              params={"content": "true"}, timeout=(5, 35), allow_redirects=False)
            res.raise_for_status()
            good[board] = parse_board(board, res.json(), now)
            print(board, len(good[board]), flush=True)
        except (requests.RequestException, KeyError, ValueError, TypeError, AttributeError) as exc:
            print(f"::warning::{board} skipped ({type(exc).__name__})", flush=True)
    if not any(good.values()):
        raise RuntimeError("No verified openings, leaving previous database untouched")
    return good


def write(engine, boards, now):
    with engine.begin() as conn:
        metadata.create_all(conn)
        if "experience" not in {col["name"] for col in sa.inspect(conn).get_columns("profiled_jobs")}:
            conn.execute(sa.text("ALTER TABLE profiled_jobs ADD COLUMN experience INTEGER NOT NULL DEFAULT 0"))
        stats = refresh(conn, boards, now)
        rows = publishable(conn, now)
        if not any(r["misses"] == 0 for r in rows):
            raise RuntimeError("Refusing empty publication")
    print("Refresh", stats, "visible", len(rows))
    return dict(updated=now.isoformat(), checked=sorted(boards), jobs=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--postgres", action="store_true", help="Update a dedicated PostgreSQL database")
    args = parser.parse_args()
    if args.postgres:
        url = os.environ["DATABASE_URL"].replace("postgres://", "postgresql://", 1)
        if not url.startswith("postgresql"):
            raise ValueError("PostgreSQL URL required")
    else:
        url = "sqlite:///jobs.sqlite3"
    now = datetime.now(timezone.utc).replace(microsecond=0)
    document = write(sa.create_engine(url), collect(now), now)
    if not args.postgres:
        output = Path("jobs.json")
        temp = output.with_suffix(".tmp")
        temp.write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
        temp.replace(output)


if __name__ == "__main__":
    main()
