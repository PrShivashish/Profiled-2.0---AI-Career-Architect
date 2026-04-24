import os
import sys
import pandas as pd
from sqlalchemy import create_engine, text, inspect
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables
load_dotenv()

# Database Configuration
DB_URL = os.getenv("DB_URL")
if not DB_URL:
    print("❌ ERROR: DB_URL environment variable is not set.")
    print("   Set the DB_URL secret in GitHub repository Settings → Secrets and variables → Actions.")
    sys.exit(1)

# Setup Paths
BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
CSV_PATH = DATA_DIR / "linkedin_jobs_india.csv"

def ingest_data():
    print(f"📂 Looking for data at: {CSV_PATH}")

    if not CSV_PATH.exists():
        print(f"❌ ERROR: CSV file not found at {CSV_PATH}")
        print("   Please run 'python scripts/linkedin_scraper.py' first.")
        sys.exit(1)

    try:
        # Read CSV
        print("📖 Reading CSV file...")
        jobs = pd.read_csv(CSV_PATH)
        # Normalize column names to lowercase to match DB schema
        jobs.columns = [c.lower() for c in jobs.columns]
        print(f"✅ CSV Loaded Successfully. Rows: {len(jobs)}")

        if len(jobs) < 50:
            print("⚠️ WARNING: CSV has very few rows. Did the scraper finish?")

        # Connect to DB
        print("🔌 Connecting to Database...")
        engine = create_engine(DB_URL)

        # Test Connection
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            print("✅ Database connection successful.")

        # Check if table already exists so we can do incremental upsert
        inspector = inspect(engine)
        table_exists = inspector.has_table("linkedin_jobs")

        if table_exists:
            # Load only the URLs already in the DB to avoid replacing existing data
            existing_urls = set(
                pd.read_sql("SELECT url FROM linkedin_jobs", engine)["url"]
                .str.strip()
                .str.lower()
            )

            # Normalize CSV URLs once, then filter out rows already in the DB
            normalized_csv_urls = jobs["url"].str.strip().str.lower()
            new_jobs = jobs[~normalized_csv_urls.isin(existing_urls)]

            print(
                f"📊 Total in CSV: {len(jobs)} | Already in DB: {len(existing_urls)} | New: {len(new_jobs)}"
            )

            if len(new_jobs) == 0:
                print("ℹ️ No new jobs to ingest. Database is already up to date.")
                return

            print(f"🚀 Appending {len(new_jobs)} new jobs to 'linkedin_jobs' table...")
            new_jobs.to_sql("linkedin_jobs", engine, if_exists="append", index=False)
        else:
            # First run — create the table from scratch
            print("🚀 Creating 'linkedin_jobs' table and uploading all data...")
            jobs.to_sql("linkedin_jobs", engine, if_exists="replace", index=False)

        total_in_db = pd.read_sql(
            "SELECT COUNT(*) AS cnt FROM linkedin_jobs", engine
        ).iloc[0]["cnt"]
        print("🎉 SUCCESS: Data ingestion complete.")
        print(f"   Total Jobs in DB: {total_in_db}")

    except Exception as e:
        print(f"❌ CRITICAL ERROR during ingestion: {e}")
        sys.exit(1)

if __name__ == "__main__":
    ingest_data()