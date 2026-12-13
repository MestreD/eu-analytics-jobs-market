#!/usr/bin/env bash
# Daily run: extract -> load -> dbt build. Called from cron on the home server.
# Stops at the first failing step and sends a Telegram message with the end of the log.

set -uo pipefail

cd "$(dirname "$0")"
mkdir -p logs
LOG="logs/run_daily_$(date +%F).log"
PY=venv/bin/python
DBT=venv/bin/dbt

# .env has the API key, the LinkedIn DB path and the Telegram details
set -a
[ -f .env ] && . ./.env
set +a

notify() {
    if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] || [ -z "${TELEGRAM_CHAT_ID:-}" ]; then
        return
    fi
    curl -s -o /dev/null "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
        --data-urlencode "chat_id=${TELEGRAM_CHAT_ID}" \
        --data-urlencode "text=$1"
}

step() {
    local name="$1"; shift
    echo "== $(date '+%F %T') $name" >> "$LOG"
    if ! "$@" >> "$LOG" 2>&1; then
        echo "== FAILED: $name" >> "$LOG"
        notify "jobs-market: '$name' failed on $(hostname)
$(tail -n 15 "$LOG")"
        exit 1
    fi
}

step "extract himalayas" $PY extract/himalayas.py
step "extract linkedin"  $PY extract/linkedin.py
step "load himalayas"    $PY load.py --source himalayas
step "load linkedin"     $PY load.py --source linkedin
step "dbt build"         $DBT build --target prod --profiles-dir .

echo "== $(date '+%F %T') done" >> "$LOG"
