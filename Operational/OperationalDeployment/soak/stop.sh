#!/bin/bash
# Stops the soak run: the conductor (which stops the fprime-yamcs it started) and the flight software.
# Usage: soak/stop.sh [ssh host of the flight computer]
set -uo pipefail
flight="${1:-pi}"
systemctl --user stop operational-soak || true
ssh -n "${flight}" "pkill -f './Operational_OperationalDeploymen[t]'" || true
echo "stop: conductor and flight software stopped; the record stays in soak/run"
