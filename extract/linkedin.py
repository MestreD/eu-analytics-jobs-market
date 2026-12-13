"""Export LinkedIn ads from my job-alert database (SQLite) to raw JSON.

LinkedIn has no jobs API. My job-alert setup already parses the alert emails
into empleo.db, so this just reads that file (read-only) and writes the ads
to data/raw/linkedin/YYYY-MM-DD/ in the same format as the Himalayas files.
Private data: only aggregates go anywhere public.

DB path: --db or LINKEDIN_DB_PATH in .env

    python extract/linkedin.py              # last 7 days
    python extract/linkedin.py --days 0     # everything (first load)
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
FILE_PREFIX = "linkedin_alerts"  # ends up as search_keyword in BigQuery


def read_env(path):
    # same tiny .env reader as in himalayas.py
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
    # mode=ro so this can never write to the alerts DB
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
    # chunks of 200 named like API pages, so load.py treats both sources the same
    for old in out_dir.glob(f"{FILE_PREFIX}_p*.json"):  # clean up if rerun the same day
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
