#!/usr/bin/env bash
# For a host cron/systemd timer; requires Python 3.10+ and Docker Compose.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
mkdir -p .cache
exec 9>.cache/update-docker.lock
flock 9
report=$(mktemp /tmp/lottery-update-report.XXXXXX)
trap 'rm -f "$report"' EXIT
python3 scripts/update_lotto_data.py --report "$report"
fingerprint=$(python3 - <<'PY'
from pathlib import Path
import hashlib
h = hashlib.sha256()
for name in ['data/lotto_draws.json', 'data/metadata.json', 'data/analysis/event_statistics.json',
             'data/events/calendar_metadata.json', 'data/events/holiday_periods.json', 'data/events/elections.csv']:
    h.update(Path(name).read_bytes())
print(h.hexdigest())
PY
)
# Retry a previously failed restart even when the next fetch has no new data.
if [ "$(cat .cache/docker-data.sha256 2>/dev/null || true)" != "$fingerprint" ]; then
  docker compose restart web
  docker compose up -d --wait web
  printf '%s\n' "$fingerprint" > .cache/docker-data.sha256
fi
