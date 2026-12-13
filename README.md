# eu-analytics-jobs-market

I work as a data analyst at a consumer lending fintech in Barcelona and I'm moving into analytics engineering, ideally a remote role. I kept reading "learn X, Y and Z" advice and wanted real numbers instead, so I built this: a small daily pipeline that collects data job ads, loads them into BigQuery and models them with dbt.

The questions it tries to answer are mine:

- Which skills show up most in the jobs I'd apply to, and which of them I don't have yet
- Whether a neighbouring role (data engineer, BI developer, product analyst...) pays more or has more remote openings
- Where the higher salaries are
- How all of that moves week to week

## How it works

```
Himalayas API ──> extract/himalayas.py ──┐
                                         ├──> data/raw/{source}/{date}/*.json ──> load.py ──> BigQuery (raw) ──> dbt ──> marts
my job alerts ──> extract/linkedin.py ───┘
```

Everything runs once a day from `run_daily.sh` on a small Linux box at home (cron). If a step fails I get a Telegram message.

**Sources**

- [Himalayas](https://himalayas.app) public API: remote jobs that can be done from Spain, searched with the keywords in `config/searches.yml`. Job data from Himalayas.
- LinkedIn: LinkedIn has no jobs API, so I reuse my own job-alert setup, which stores the alert emails in SQLite. `extract/linkedin.py` opens that file read-only. This data is private: the raw ads never leave my machine and BigQuery, only aggregated tables are shared.

I looked at Adzuna, Remotive and Arbeitnow too. Remotive's free API kept returning the same handful of jobs, Arbeitnow is mostly on-site, and Adzuna's useful tier is paid, so they're out for now.

**Load**

`load.py` puts each day's files into `raw.{source}_jobs` with a BigQuery load job (free, unlike streaming). The table is partitioned by load date and every run overwrites only its own day, so running it twice doesn't duplicate anything. Each ad is stored as the original JSON string and parsed later in dbt, so a change in the API doesn't break the load.

**dbt models**

| Layer | Model | What it does |
|---|---|---|
| staging | `stg_himalayas__jobs` | Parses the JSON, one row per job per day. The same job comes back from several searches, so it's deduplicated and keeps the list of keywords that found it. |
| staging | `stg_linkedin__jobs` | Renames the columns (the source DB is in Spanish), adds the LinkedIn URL. |
| intermediate | `int_jobs_unioned` | Both sources with the same columns, plus role family (from the title), open to Spain, seniority and salary in EUR per year. |
| intermediate | `int_job_requirements` | Which skills from `seeds/requirements.csv` appear in each description. |
| intermediate | `int_jobs_latest` | One row per job, data roles only. |
| marts | `fct_jobs_weekly` | New jobs per week, source and role family. |
| marts | `fct_requirements_weekly` | Share of jobs asking for each skill, per week and role family. |
| marts | `fct_role_families` | Last 90 days per role family: volume, remote open to Spain, salary quartiles, top skills. |

Seeds: the skill list (`requirements.csv`), approximate exchange rates and the title patterns used to assign role families.

Salaries are a mess in the raw data: annual, monthly and hourly, in about ten currencies, and some are clearly wrong (3,000 USD a year). I convert the midpoint of the range to EUR per year and drop anything outside 15k to 400k.

## First look (13 Dec 2026, one day of data)

Too early to draw conclusions, but the first snapshot already says something:

- Across everything my Himalayas searches returned (remote, open to Spain): Python appears in 37% of descriptions, SQL 31%, AWS 17%, Git 15%, CI/CD 15%, Azure 15%. dbt only 6%.
- Median published salary: around 50k EUR for data analyst and data engineer, around 70k for analytics engineer (only 6 ads with a salary, so take it with a pinch of salt).
- Cloud platforms are the most common gap compared with my CV.

## Running it

You need Python 3, a Google Cloud project with BigQuery and a service account key with BigQuery Data Editor and Job User.

```bash
python -m venv venv
source venv/bin/activate            # Windows: .\venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env                # then fill it in
# put the service account key in credentials/cargador.json

python extract/himalayas.py --keyword dbt --max-pages 2   # quick test
python load.py --source himalayas
dbt build --profiles-dir .
```

`./run_daily.sh` runs the whole thing (dbt with the `prod` target).

`data/`, `.env` and `credentials/` are git-ignored on purpose.

## Next

- Move the daily run from cron to Airflow
- A small dashboard on top of the marts
- Compare my CV against the market automatically (private)
- Deduplicate jobs that appear in both sources
- Maybe add Adzuna if Himalayas turns out to be too thin

## License

MIT
