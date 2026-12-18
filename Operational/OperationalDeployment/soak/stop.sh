#!/bin/bash
# Stops the soak run: the conductor (which ends the test in progress, recorded as stopped, and stops the
# fprime-yamcs it started) and the flight software that soak/setup.sh started. Nothing else on the bench is
# touched.
# Usage: soak/stop.sh [ssh host of the flight computer] [directory on it]
set -uo pipefail
flight="${1:-pi}"
remote="${2:-operational-soak}"
cd "$(dirname "$0")/.."
# Says that this stop is on purpose: the report then states it and does not fail for the silence after it
[ ! -d soak/run ] || touch soak/run/stop-requested
systemctl --user stop operational-soak || true
# Only the process setup.sh recorded, and only while it still is the flight software
ssh -n "${flight}" "cd ${remote} 2>/dev/null || exit 0; pid=\$(cat fsw.pid 2>/dev/null) || exit 0; \
    grep -q Operational_OperationalDeployment /proc/\${pid}/cmdline 2>/dev/null || { rm -f fsw.pid; exit 0; }; \
    kill \${pid}; for _ in \$(seq 20); do [ -e /proc/\${pid} ] || break; sleep 0.5; done; \
    [ ! -e /proc/\${pid} ] && rm -f fsw.pid" \
    || { echo "stop: the flight software on ${flight} could not be stopped" >&2; exit 1; }
echo "stop: conductor and the flight software of this run stopped; the record stays in soak/run"
