"""Extract LinkedIn job ads from the private job-search database.

LinkedIn has no public jobs API. The ads come from a separate private system
that reads LinkedIn job-alert emails every day and stores them in a SQLite
file (empleo.db). This script opens that file READ-ONLY, so it can never
change it, and saves the ads seen recently as raw JSON files under
data/raw/linkedin/{YYYY-MM-DD}/, in the same shape load.py expects.

The data is private: raw files stay on the machine and in BigQuery; only
aggregated tables are ever published.

The path to empleo.db comes from --db or from LINKEDIN_DB_PATH in .env.

Usage (from the repo root, with the virtual environment active):
    python extract/linkedin.py              # ads seen in the last 7 days
    python extract/linkedin.py --days 0     # every ad ever stored (backfill)
"""

import argparse
import datetime as dt
import json
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = REPO_ROOT / ".env"
RAW_DIR = REPO_ROOT / "data" / "raw" / "linkedin"
DEFAULT_DAYS = 7
JOBS_PER_FILE = 200
FILE_PREFIX = "linkedin_alerts"  # load.py reads it as the search keyword


def read_env(path):
    """Read KEY=VALUE lines from a .env file into a dict."""
    values = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def read_jobs(db_path, days):
    """Return the ads last seen in the last `days` days (all ads if days is 0)."""
    # mode=ro: SQLite refuses any write, so the job-search system is never touched
    con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    query = "SELECT * FROM ofertas"
    params = ()
    if days:
        since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
        query += " WHERE ultima_vez >= ?"
        params = (since,)
    rows = [dict(row) for row in con.execute(query + " ORDER BY job_id", params)]
    con.close()
    return rows


def write_files(jobs, out_dir):
    """Save the ads in files of JOBS_PER_FILE, like the pages of an API."""
    for old in out_dir.glob(f"{FILE_PREFIX}_p*.json"):  # rerun the same day: start clean
        old.unlink()
    files = 0
    for start in range(0, len(jobs), JOBS_PER_FILE):
        files += 1
        chunk = {"jobs": jobs[start:start + JOBS_PER_FILE]}
        out_file = out_dir / f"{FILE_PREFIX}_p{files}.json"
        out_file.write_text(json.dumps(chunk, ensure_ascii=False), encoding="utf-8")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, help="path to empleo.db (default: LINKEDIN_DB_PATH in .env)")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS,
                        help=f"ads seen in the last N days, 0 = all (default {DEFAULT_DAYS})")
    args = parser.parse_args()

    db_path = args.db or read_env(ENV_FILE).get("LINKEDIN_DB_PATH")
    if not db_path:
        sys.exit("Give --db or set LINKEDIN_DB_PATH in .env")
    db_path = Path(db_path).expanduser()
    if not db_path.exists():
        sys.exit(f"Database not found: {db_path}")

    jobs = read_jobs(db_path, args.days)
    if not jobs:
        sys.exit("No LinkedIn ads in that period: nothing saved")

    run_date = dt.date.today().isoformat()
    out_dir = RAW_DIR / run_date
    out_dir.mkdir(parents=True, exist_ok=True)
    files = write_files(jobs, out_dir)
    period = "all time" if args.days == 0 else f"last {args.days} days"
    print(f"LinkedIn extract {run_date}: {len(jobs)} ads ({period}) "
          f"in {files} files in {out_dir.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
