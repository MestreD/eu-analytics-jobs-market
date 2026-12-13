"""Download remote job ads from Himalayas, one JSON file per results page.

Runs every keyword in config/searches.yml and saves the responses untouched
in data/raw/himalayas/YYYY-MM-DD/. No cleaning here, that's dbt's job.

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
    # tiny .env reader, not worth adding python-dotenv for this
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
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)["himalayas"]


def slugify(text):
    # "power bi" -> "power_bi"
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def fetch_page(session, keyword, country, page):
    # retry on 429 and 5xx, wait a bit longer each time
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
    pages = jobs = 0
    for page in range(1, max_pages + 1):
        data = fetch_page(session, keyword, country, page)
        page_jobs = data.get("jobs") or []
        if not page_jobs:  # stop on an empty page, not a short one (short pages happen)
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
        except Exception as error:  # keep going with the other keywords
            failed.append(keyword)
            print(f"  {keyword:<32} FAILED: {error}")

    print(f"Done: {total_jobs} jobs saved in {out_dir.relative_to(REPO_ROOT)}")
    if failed:
        print(f"Failed keywords ({len(failed)}): {', '.join(failed)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
