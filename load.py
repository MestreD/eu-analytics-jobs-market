"""Load one day of raw extract files into BigQuery.

Reads the JSON files that an extract script saved under
data/raw/{source}/{YYYY-MM-DD}/ and loads every job ad as one row into the
table raw.{source}_jobs. Each job is kept as untouched JSON text in the
column raw_json: parsing and cleaning happen later in dbt (staging models).

The table is partitioned by load_date and each run replaces only that day's
partition, so running the same day twice never creates duplicates.

Uses a BigQuery load job (free), not streaming inserts (paid).

Usage (from the repo root, with the virtual environment active):
    python load.py                      # today's Himalayas files
    python load.py --date 2026-12-13    # a past day
    python load.py --dry-run            # count rows, load nothing
"""

import argparse
import datetime as dt
import io
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
RAW_DIR = REPO_ROOT / "data" / "raw"
CREDENTIALS_FILE = REPO_ROOT / "credentials" / "cargador.json"
DATASET = "raw"
LOCATION = "EU"
SOURCES = ["himalayas", "linkedin"]


def read_rows(source, load_date):
    """Turn every job in the day's files into one row (a dict)."""
    day_dir = RAW_DIR / source / load_date.isoformat()
    files = sorted(day_dir.glob("*.json"))
    if not files:
        sys.exit(f"No files in {day_dir.relative_to(REPO_ROOT)}: run the extract first")

    loaded_at = dt.datetime.now(dt.timezone.utc).isoformat()
    rows = []
    for path in files:
        # 'analytics_engineer_p3' -> keyword 'analytics_engineer', page 3
        keyword, _, page = path.stem.rpartition("_p")
        data = json.loads(path.read_text(encoding="utf-8"))
        for job in data.get("jobs") or []:
            rows.append({
                "load_date": load_date.isoformat(),
                "search_keyword": keyword,
                "page": int(page),
                "source_file": path.name,
                "raw_json": json.dumps(job, ensure_ascii=False),
                "loaded_at": loaded_at,
            })
    return files, rows


def load_rows(source, load_date, rows):
    """Replace the day's partition of raw.{source}_jobs with these rows."""
    from google.cloud import bigquery  # imported here so --dry-run works without it

    client = bigquery.Client.from_service_account_json(
        str(CREDENTIALS_FILE), location=LOCATION
    )
    table_id = f"{client.project}.{DATASET}.{source}_jobs"

    schema = [
        bigquery.SchemaField("load_date", "DATE", mode="REQUIRED"),
        bigquery.SchemaField("search_keyword", "STRING"),
        bigquery.SchemaField("page", "INTEGER"),
        bigquery.SchemaField("source_file", "STRING"),
        bigquery.SchemaField("raw_json", "STRING"),
        bigquery.SchemaField("loaded_at", "TIMESTAMP"),
    ]
    table = bigquery.Table(table_id, schema=schema)
    table.time_partitioning = bigquery.TimePartitioning(field="load_date")
    client.create_table(table, exists_ok=True)  # only the first time

    # 'table$20261213' points at one partition: WRITE_TRUNCATE replaces just that day
    partition_id = f"{table_id}${load_date:%Y%m%d}"
    job_config = bigquery.LoadJobConfig(
        schema=schema,
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    ndjson = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    job = client.load_table_from_file(
        io.BytesIO(ndjson.encode("utf-8")), partition_id, job_config=job_config
    )
    job.result()  # wait; raises if BigQuery rejected the load
    return table_id, job.output_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", choices=SOURCES, default="himalayas")
    parser.add_argument("--date", type=dt.date.fromisoformat, default=dt.date.today(),
                        help="day folder to load, YYYY-MM-DD (default: today)")
    parser.add_argument("--dry-run", action="store_true",
                        help="read the files and count rows, without loading")
    args = parser.parse_args()

    files, rows = read_rows(args.source, args.date)
    print(f"{args.source} {args.date}: {len(files)} files, {len(rows)} jobs")
    if args.dry_run:
        print("Dry run: nothing loaded")
        return

    if not CREDENTIALS_FILE.exists():
        sys.exit(f"Missing {CREDENTIALS_FILE.relative_to(REPO_ROOT)}")
    table_id, loaded = load_rows(args.source, args.date, rows)
    print(f"Loaded {loaded} rows into {table_id} (partition {args.date})")


if __name__ == "__main__":
    main()
