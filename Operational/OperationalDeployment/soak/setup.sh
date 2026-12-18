#!/bin/bash
# Sets up the soak run on the ground host: installs the flight software on the flight computer, starts it,
# and starts the conductor as a user service that runs until soak/stop.sh.
#
# Usage: soak/setup.sh <flight artifacts> [ssh host of the flight computer] [directory on it]
#   SOAK_CONTEXT names another context file than soak/context.json (a compressed bench day, for example).
#   <flight artifacts>: Operational_OperationalDeployment (aarch64), PrmDb.dat, seqSched.tbl with the start-up
#   row, startup.wasm, and OperationalDeploymentTopologyDictionary.json of the same build.
# Needs on this host: the Python environment of requirements.txt and ground/ active, and fprime-wasm.
# Refuses to start when a conductor or a flight software is already running: the bench is shared.
set -euo pipefail
artifacts="$(cd "${1:?directory of the flight artifacts}" && pwd)"
flight="${2:-pi}"
remote="${3:-operational-soak}"
unit=operational-soak
cd "$(dirname "$0")/.."
context="${SOAK_CONTEXT:-soak/context.json}"
[ -f "${context}" ] || { echo "setup: ${context} is missing" >&2; exit 1; }

for file in Operational_OperationalDeployment PrmDb.dat seqSched.tbl startup.wasm OperationalDeploymentTopologyDictionary.json; do
    [ -f "${artifacts}/${file}" ] || { echo "setup: ${artifacts}/${file} is missing" >&2; exit 1; }
done
if systemctl --user is-active --quiet "${unit}"; then
    echo "setup: ${unit} is running; soak/stop.sh first" >&2; exit 1
fi
running="$(ssh -n "${flight}" "pgrep -f 'Operational_OperationalDeploymen[t]' || true")" \
    || { echo "setup: cannot reach ${flight}" >&2; exit 1; }
if [ -n "${running}" ]; then
    echo "setup: a flight software is running on ${flight}; stop it first" >&2; exit 1
fi
if curl -s -o /dev/null --max-time 5 localhost:8090/api; then
    echo "setup: a YAMCS already answers on port 8090; stop it first" >&2; exit 1
fi

dictionary=../../build-artifacts/aarch64-clang-linux/Operational_OperationalDeployment/dict
mkdir -p "${dictionary}"
cp "${artifacts}/OperationalDeploymentTopologyDictionary.json" "${dictionary}/"
cp "${artifacts}/OperationalDeploymentTopologyDictionary.json" seq/dictionary/

# The directory on the flight computer is this run's: a new one, or one an earlier setup.sh marked
ssh -n "${flight}" "if [ -e ${remote} ] && [ ! -e ${remote}/.operational-soak ]; then exit 3; fi; \
    mkdir -p ${remote} && cd ${remote} && touch .operational-soak \
    && rm -rf DpCat uplink collectSched.tbl bootCount.dat fsw.log fsw.pid && mkdir uplink" \
    || { [ $? -eq 3 ] && echo "setup: ${flight}:${remote} exists and is not a directory of a soak run; name another" >&2 \
         || echo "setup: cannot prepare ${flight}:${remote}" >&2; exit 1; }
# A new campaign: no record, table rows, staged sequences, ground archive or start count carried over. The
# record and the YAMCS archive of the run before are kept aside.
if [ -d soak/run ] || [ -d yamcs-data ]; then
    old="soak/old/$(date -u +%Y%m%dT%H%M%SZ)"
    mkdir -p "${old}"
    [ ! -d soak/run ] || mv soak/run "${old}/run"
    [ ! -d yamcs-data ] || mv yamcs-data "${old}/yamcs-data"
fi
mkdir -p soak/run
scp -q "${artifacts}/Operational_OperationalDeployment" "${artifacts}/PrmDb.dat" "${artifacts}/seqSched.tbl" \
    "${artifacts}/startup.wasm" "${flight}:${remote}/"

# The conductor starts fprime-yamcs from fprime-gds.yml; the flight software connects to its link emulator
systemd-run --user --unit "${unit}" --collect --working-directory "$(pwd)" \
    --setenv PATH="${PATH}" --property KillSignal=SIGINT --property KillMode=mixed --property TimeoutStopSec=120 \
    --property Restart=on-failure --property RestartSec=30 \
    --property StandardOutput="append:$(pwd)/soak/run/conduct.log" --property StandardError=inherit \
    fprime-operational-ground conduct "${context}" --config fprime-gds.yml
# From here a failure stops the conductor again: no half-started run is left
trap 'systemctl --user stop "${unit}" || true' EXIT
answered=no
for _ in $(seq 60); do
    curl -s -o /dev/null --max-time 5 localhost:8090/api/instances/fprime-project && { answered=yes; break; }
    systemctl --user is-active --quiet "${unit}" || { tail -n 20 soak/run/conduct.log >&2; exit 1; }
    sleep 3
done
[ "${answered}" = yes ] || { echo "setup: YAMCS did not answer in 180 s" >&2; exit 1; }
gateway="$(ssh -n "${flight}" 'echo ${SSH_CLIENT%% *}')"
ssh -n "${flight}" "cd ${remote} && (setsid nohup ./Operational_OperationalDeployment -a ${gateway} -p 50001 >> fsw.log 2>&1 < /dev/null & echo \$! > fsw.pid)"
trap - EXIT
echo "setup: conductor ${unit} started; flight software started on ${flight}, connecting to ${gateway}:50001"
echo "setup: enable lingering (loginctl enable-linger) for the run to outlive this login"
