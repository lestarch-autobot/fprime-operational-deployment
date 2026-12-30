#!/bin/sh
# The `kill` disturbance of the soak: the flight software loses power (SIGKILL). Its service starts it
# again (soak-setup of fprime-actions: Restart=on-failure), which is the one restart the report allows.
set -eu
host="${SOAK_FSW_HOST:-fprime@192.168.10.2}"
exec ssh -o BatchMode=yes -o ConnectTimeout=10 "${host}" \
    systemctl --user kill --signal=KILL "fprime-soak-fsw-${SOAK_NAME:-operational}"
