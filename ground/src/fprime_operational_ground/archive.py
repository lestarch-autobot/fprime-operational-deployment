"""Keeps the YAMCS archive of a long run small.

    record of the passes -> times to keep -> delete from tm, events, pp, cmdhist -> ground started again

Two things grow in yamcs-data. The rows of the archive: those of `archive_tables` (telemetry packets,
events, parameters, command history: all unless named) older than `keep_archive_h` are deleted, but
for the time around a pass that did not pass, which stays to be looked at. And the write-ahead logs of
RocksDB, most of the size: YAMCS folds them into its tables only when it starts, so the conductor starts
the ground again, between passes and at most once in RESTART_EVERY, when yamcs-data is larger than
`archive_restart_mb`. The samples of the growth tracking are in the run directory and are not touched.
"""

from __future__ import annotations

import datetime as dt
import http.client
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from fprime_link_emulator.conduct import report

from . import ops, opsplan

# The table of each name of archive_tables; every one is keyed by gentime
TABLES = {"telemetry": "tm", "events": "events", "parameters": "pp", "commands": "cmdhist"}
MARGIN = dt.timedelta(minutes=15)  # kept before the start and after the end of a pass that did not pass
STEP = dt.timedelta(hours=1)  # rows are deleted when this much more can go
RESTART_EVERY = dt.timedelta(hours=24)
RETRY = dt.timedelta(minutes=10)  # before an archive that did not answer is asked again
CLEAR = dt.timedelta(minutes=2)  # nothing is deleted this near before a pass, or in one: its test is on time
TIMEOUT_S = 30
PRUNED = "archive-pruned.json"
UTC = dt.timezone.utc


def evidence(context: ops.Context, now: dt.datetime) -> list[dict]:
    """The records of the run that did not pass, to be looked at: also a pass with a failed disturbance
    command, and a pass of the plan that ended without any record (the conductor was down)."""
    records = ops.read_records(context.run_dir)
    found = [record for record in records if record.get("verdict") != "pass" or report.failures_of(record)]
    names = {record["pass"] for record in records}
    for item in _planned(context):
        if item["name"] not in names and item["end"] <= now:
            found.append({"pass": item["name"], "verdict": "missed",
                          "start": item["start"].isoformat(), "end": item["end"].isoformat()})
    return found


def _planned(context: ops.Context) -> list[dict]:
    try:
        return opsplan.load_passes(context.plan)[0]
    except (OSError, ValueError):  # PlanError is a ValueError
        return []


def kept(records: list[dict]) -> list[tuple[dt.datetime, dt.datetime]]:
    """The times whose rows stay: around every record of `evidence`, in order and merged."""
    spans = sorted(
        (dt.datetime.fromisoformat(record["start"]) - MARGIN, _ended(record) + MARGIN) for record in records
    )
    merged: list[tuple[dt.datetime, dt.datetime]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _ended(record: dict) -> dt.datetime:
    end = dt.datetime.fromisoformat(record["end"])
    return max(end, dt.datetime.fromisoformat(record["finished"])) if record.get("finished") else end


def spans_to_delete(
    records: list[dict], since: dt.datetime | None, until: dt.datetime
) -> list[tuple[dt.datetime | None, dt.datetime]]:
    """The times between `since` (None: the beginning) and `until` outside the times that stay."""
    spans: list[tuple[dt.datetime | None, dt.datetime]] = []
    at = since
    for start, end in kept(records):
        if at is not None and end <= at:
            continue
        if start >= until:
            break
        if at is None or start > at:
            spans.append((at, start))
        at = end
    if at is None or at < until:
        spans.append((at, until))
    return spans


def _time(when: dt.datetime) -> str:
    # YAMCS reads a time without offset or with Z as UTC, and matches nothing with any other offset
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def statements(spans: list[tuple[dt.datetime | None, dt.datetime]], names: tuple[str, ...] = ops.ARCHIVE_TABLES) -> list[str]:
    return [
        f"delete from {TABLES[name]} where "
        + ("" if start is None else f"gentime >= '{_time(start)}' and ")
        + f"gentime < '{_time(end)}'"
        for start, end in spans
        for name in names
    ]


def execute(context: ops.Context, statement: str) -> None:
    request = urllib.request.Request(
        f"http://{context.yamcs}/api/archive/{context.instance}:executeSql",
        data=json.dumps({"statement": statement}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as reply:
        reply.read()


_retry_at: dict[Path, dt.datetime] = {}


def prune(context: ops.Context, now: dt.datetime, execute=execute) -> int:
    """Delete the rows older than keep_archive_h, STEP at a time; gives the number of statements run. A
    pass still in progress then is younger than that, as long as keep_archive_h is longer than a pass. An
    archive that does not answer is asked again after RETRY, and never near a pass."""
    if context.keep_archive_h is None:
        return 0
    path = context.run_dir / PRUNED
    if now < _retry_at.get(path, now):
        return 0
    done = ops.load_json(path, None) or {}
    since = dt.datetime.fromisoformat(done["until"]) if done.get("until") else None
    until = now - dt.timedelta(hours=context.keep_archive_h)
    if since is not None and until - since < STEP:
        return 0
    if any(item["start"] - CLEAR <= now <= item["end"] for item in _planned(context)):
        return 0
    todo = statements(spans_to_delete(evidence(context, now), since, until), context.archive_tables)
    try:
        for statement in todo:
            execute(context, statement)
        ops.store_json(path, {"until": until.isoformat()})
    except (OSError, http.client.HTTPException) as error:  # URLError is an OSError
        print(f"archive: {error}; tried again later", flush=True)
        _retry_at[path] = now + RETRY
        return 0
    return len(todo)


def size_mb(path: Path) -> float:
    """The disk space of a directory as du gives it: what is allocated, which for a write-ahead log is more
    than what is written."""
    blocks = 0
    for folder, _, files in os.walk(path):  # YAMCS deletes its files as it goes: what is gone is not counted
        for name in files:
            try:
                blocks += os.lstat(os.path.join(folder, name)).st_blocks
            except OSError:
                pass
    return blocks * 512 / 1e6


class Restarts:
    """Says when the ground is to be started again: yamcs-data is above archive_restart_mb and the ground
    has been up for RESTART_EVERY."""

    def __init__(self, context: ops.Context, data_dir: Path, now: dt.datetime):
        self.context, self.data_dir, self.last = context, Path(data_dir), now

    def __call__(self, now: dt.datetime) -> bool:
        if self.context.archive_restart_mb is None or now - self.last < RESTART_EVERY:
            return False
        if not self.data_dir.is_dir():
            print(f"archive: no {self.data_dir}: the ground is not started again for its size", flush=True)
            self.last = now  # said once in RESTART_EVERY
            return False
        if size_mb(self.data_dir) <= self.context.archive_restart_mb:
            return False
        self.last = now
        return True
