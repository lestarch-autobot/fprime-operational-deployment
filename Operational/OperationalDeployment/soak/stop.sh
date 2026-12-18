#!/bin/bash
# Stops the soak run: the conductor (which stops the fprime-yamcs it started) and the flight software that
# soak/setup.sh started. Nothing else on the bench is touched.
# Usage: soak/stop.sh [ssh host of the flight computer] [directory on it]
set -uo pipefail
flight="${1:-pi}"
remote="${2:-opdeploy}"
systemctl --user stop operational-soak || true
# Only the process setup.sh recorded, and only while it still is the flight software
ssh -n "${flight}" "cd ${remote} && pid=\$(cat fsw.pid 2>/dev/null) && [ -n \"\${pid}\" ] \
    && grep -q Operational_OperationalDeployment /proc/\${pid}/cmdline 2>/dev/null && kill \${pid} && rm -f fsw.pid" \
    || echo "stop: no flight software of this run on ${flight}"
echo "stop: conductor stopped; the record stays in soak/run"
