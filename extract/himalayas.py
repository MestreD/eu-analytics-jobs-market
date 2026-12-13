"""Extract remote job ads from the Himalayas API and store them raw.

For each keyword in config/searches.yml, walk the search results page by
page and save every API response exactly as received, one JSON file per
page, under data/raw/himalayas/<YYYY-MM-DD>/.

Nothing is cleaned or filtered here: that happens later in dbt. Keeping the
raw responses means the whole history can be reprocessed if the models change.

Usage (from the repo root, with the virtual environment active):
    python extract/himalayas.py
    python extract/himalayas.py --keyword dbt --max-pages 2   # quick test
"""

import argparse
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

import requests
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = REPO_ROOT / "config" / "searches.yml"
ENV_FILE = REPO_ROOT / ".env"
RAW_DIR = REPO_ROOT / "data" / "raw" / "himalayas"

API_URL = "https://himalayas.app/jobs/api/search"
SECONDS_BETWEEN_CALLS = 1
MAX_RETRIES = 3
TIMEOUT_SECONDS = 30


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


def load_config(path):
    """Return the 'himalayas' section of config/searches.yml."""
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)["himalayas"]


def slugify(text):
    """'analytics engineer' -> 'analytics_engineer' (safe for file names)."""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def fetch_page(session, keyword, country, page):
    """Call the search endpoint once; retry on rate limits and server errors."""
    params = {"q": keyword, "country": country, "page": page}
    for attempt in range(1, MAX_RETRIES + 1):
        response = session.get(API_URL, params=params, timeout=TIMEOUT_SECONDS)
        if response.status_code == 429 or response.status_code >= 500:
            wait = SECONDS_BETWEEN_CALLS * 10 * attempt
            print(f"    HTTP {response.status_code}, retrying in {wait}s")
            time.sleep(wait)
            continue
        response.raise_for_status()
        return response.json()
    response.raise_for_status()
    return response.json()


def extract_keyword(session, keyword, country, max_pages, out_dir):
    """Save every page of results for one keyword. Returns (pages, jobs)."""
    pages = jobs = 0
    for page in range(1, max_pages + 1):
        data = fetch_page(session, keyword, country, page)
        page_jobs = data.get("jobs") or []
        if not page_jobs:  # an empty page means there are no more results
            break
        out_file = out_dir / f"{slugify(keyword)}_p{page}.json"
        out_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        pages += 1
        jobs += len(page_jobs)
        time.sleep(SECONDS_BETWEEN_CALLS)
    return pages, jobs


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keyword", help="run only this keyword (for testing)")
    parser.add_argument("--max-pages", type=int, help="override max_pages")
    args = parser.parse_args()

    config = load_config(CONFIG_FILE)
    keywords = [args.keyword] if args.keyword else config["keywords"]
    max_pages = args.max_pages or config["max_pages"]
    country = config["country"]

    session = requests.Session()
    api_key = read_env(ENV_FILE).get("HIMALAYAS_API_KEY")
    if api_key:
        session.headers["Authorization"] = f"Bearer {api_key}"
    else:
        print("Warning: no HIMALAYAS_API_KEY in .env, using the lower anonymous limits")

    run_date = dt.date.today().isoformat()
    out_dir = RAW_DIR / run_date
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Himalayas extract {run_date}: {len(keywords)} keywords, country={country}")
    failed = []
    total_jobs = 0
    for keyword in keywords:
        try:
            pages, jobs = extract_keyword(session, keyword, country, max_pages, out_dir)
            total_jobs += jobs
            print(f"  {keyword:<32} {pages:>3} pages {jobs:>5} jobs")
        except Exception as error:  # one failed keyword must not stop the rest
            failed.append(keyword)
            print(f"  {keyword:<32} FAILED: {error}")

    print(f"Done: {total_jobs} jobs saved in {out_dir.relative_to(REPO_ROOT)}")
    if failed:
        print(f"Failed keywords ({len(failed)}): {', '.join(failed)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
