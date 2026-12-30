#!/bin/sh
# Prints the resource sample of the soak as one JSON object of numbers; the conductor runs it after each
# pass and the report fits the trend of each value (trends.yml). It reads and changes nothing.
#   SOAK_FSW_HOST  SSH address of the flight computer (default fprime@192.168.10.2)
#   SOAK_NAME      deployment-name of the soak actions (default operational)
set -eu
host="${SOAK_FSW_HOST:-fprime@192.168.10.2}"
name="${SOAK_NAME:-operational}"
ground="${HOME}/fprime-soak-${name}"

flight=$(ssh -o BatchMode=yes -o ConnectTimeout=10 "${host}" sh -s "${name}" <<'REMOTE'
set -eu
unit="fprime-soak-fsw-$1"
cd "${HOME}/fprime-soak-$1"
pid=$(systemctl --user show -p MainPID --value "${unit}")
[ "${pid}" -gt 0 ]
count() { if [ -d "$1" ]; then find "$1" -xdev -type f | wc -l; else echo 0; fi; }
# Start of the process in clock ticks since boot (field 22 of stat, counted after the name in brackets)
printf '"fsw_started": %s, ' "$(sed 's/^.*) //' "/proc/${pid}/stat" | cut -d' ' -f20)"
printf '"fsw_rss_kb": %s, ' "$(awk '/^VmRSS:/ {print $2}' "/proc/${pid}/status")"
printf '"fsw_threads": %s, ' "$(awk '/^Threads:/ {print $2}' "/proc/${pid}/status")"
printf '"fsw_open_files": %s, ' "$(ls "/proc/${pid}/fd" | wc -l)"
printf '"dp_files": %s, ' "$(count DpCat)"
kb() { size=$(du -sk "$1" 2>/dev/null | tail -n 1 | cut -f1); echo "${size:-0}"; }
printf '"dp_kb": %s, ' "$(kb DpCat)"
printf '"uplink_files": %s, ' "$(count uplink)"
printf '"flight_tmp_files": %s, ' "$(find /tmp -xdev -maxdepth 1 -user "$(id -un)" -type f 2>/dev/null | wc -l)"
df -Pk . | awk 'NR == 2 {printf "\"flight_disk_used_percent\": %.3f", 100 * $3 / $2}'
REMOTE
)
kb() { size=$(du -sk "$1" 2>/dev/null | tail -n 1 | cut -f1); echo "${size:-0}"; }
printf '{%s, "ground_archive_kb": %s, "ground_run_kb": %s, ' "${flight}" "$(kb "${ground}/yamcs-data")" "$(kb "${ground}/run")"
df -Pk "${ground}" | awk 'NR == 2 {printf "\"ground_disk_used_percent\": %.3f}\n", 100 * $3 / $2}'
