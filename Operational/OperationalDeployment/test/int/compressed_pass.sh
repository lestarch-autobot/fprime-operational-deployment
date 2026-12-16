#!/bin/bash
# Writes a pass plan of one short pass starting 120 s from now and lasting 150 s, and the morning sequence that
# schedules it with a collection run at the next minute. For test_morning_sequence_schedules_a_pass:
#   OPERATIONAL_MORNING_WASM=morning.wasm after copying seq/target/wasm32v1-none/release/*.wasm on board.
# Usage: test/int/compressed_pass.sh <directory for the plan and the table copy>
set -e
out="${1:?directory}"
cd "$(dirname "$0")/../.."
mkdir -p "${out}"
read -r day collect now < <(python3 - "${out}" <<'PY'
import datetime as dt, json, sys
now = dt.datetime.now(dt.timezone.utc).astimezone().replace(microsecond=0)
start, end = now + dt.timedelta(seconds=120), now + dt.timedelta(seconds=270)
collect = (now + dt.timedelta(seconds=180)).replace(second=0)
plan = {"pass_plan": 1, "timezone": "UTC", "passes": [
    {"name": "compressed-short-1", "kind": "short", "start": start.isoformat(), "end": end.isoformat()}]}
json.dump(plan, open(sys.argv[1] + "/pass-plan.json", "w"))
utc = collect.astimezone(dt.timezone.utc)
print(utc.date().isoformat(), utc.strftime("%H:%M"), now.isoformat())
PY
)
rm -f "${out}/ops-tables.json"
fprime-operational-ground plan-morning --plan "${out}/pass-plan.json" --state "${out}/ops-tables.json" \
    --day "${day}" --days 1 --collect-at "${collect}" --run-at "${now}" --not-before 20 -o seq/src/bin/morning.rs
(cd seq && fprime-wasm build)
