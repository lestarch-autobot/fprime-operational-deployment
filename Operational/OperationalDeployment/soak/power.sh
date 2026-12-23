#!/bin/bash
# The power switch of the flight computer in wake mode: starts or stops the flight software that soak/setup.sh
# installed. Both are safe to repeat. Run by the conductor (power_on, power_off of the context).
# Usage: soak/power.sh on|off [ssh host of the flight computer] [directory on it]
set -uo pipefail
action="${1:?on or off}"
flight="${2:-pi}"
remote="${3:-operational-soak}"
running="pid=\$(cat fsw.pid 2>/dev/null) && grep -q Operational_OperationalDeployment /proc/\${pid}/cmdline 2>/dev/null"
case "${action}" in
on)
    # The flight software connects to the link emulator on the computer this command comes from
    ssh -n "${flight}" "cd ${remote} || exit 1; if ${running}; then echo already on; exit 0; fi; \
        (setsid nohup ./Operational_OperationalDeployment -a \${SSH_CLIENT%% *} -p 50001 >> fsw.log 2>&1 < /dev/null & echo \$! > fsw.pid); \
        echo on"
    ;;
off)
    # SIGTERM: the orderly stop. Only the process recorded, and only while it still is the flight software
    ssh -n "${flight}" "cd ${remote} || exit 1; if ! ${running}; then rm -f fsw.pid; echo already off; exit 0; fi; \
        kill \${pid}; for _ in \$(seq 20); do [ -e /proc/\${pid} ] || break; sleep 0.5; done; \
        [ ! -e /proc/\${pid} ] && rm -f fsw.pid && echo off"
    ;;
*)
    echo "power: on or off" >&2; exit 2
    ;;
esac
