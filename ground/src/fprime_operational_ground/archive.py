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
import json
import urllib.error
import urllib.request
from pathlib import Path

from . import ops

# The table of each name of archive_tables; every one is keyed by gentime
TABLES = {"telemetry": "tm", "events": "events", "parameters": "pp", "commands": "cmdhist"}
MARGIN = dt.timedelta(minutes=15)  # kept before the start and after the end of a pass that did not pass
STEP = dt.timedelta(hours=1)  # rows are deleted when this much more can go
RESTART_EVERY = dt.timedelta(hours=24)
PRUNED = "archive-pruned.json"
UTC = dt.timezone.utc


def kept(records: list[dict]) -> list[tuple[dt.datetime, dt.datetime]]:
    """The times whose rows stay: around every pass on record that did not pass, in order and merged."""
    spans = sorted(
        (dt.datetime.fromisoformat(record["start"]) - MARGIN, _ended(record) + MARGIN)
        for record in records
        if record.get("verdict") != "pass"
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
    with urllib.request.urlopen(request, timeout=120) as reply:
        reply.read()


def prune(context: ops.Context, now: dt.datetime, execute=execute) -> int:
    """Delete the rows older than keep_archive_h, STEP at a time; gives the number of statements run. A
    pass still in progress then is younger than that, as long as keep_archive_h is longer than a pass. An
    archive that does not answer is asked again at the next step."""
    if context.keep_archive_h is None:
        return 0
    path = context.run_dir / PRUNED
    done = ops.load_json(path, None) or {}
    since = dt.datetime.fromisoformat(done["until"]) if done.get("until") else None
    until = now - dt.timedelta(hours=context.keep_archive_h)
    if since is not None and until - since < STEP:
        return 0
    todo = statements(spans_to_delete(ops.read_records(context.run_dir), since, until), context.archive_tables)
    try:
        for statement in todo:
            execute(context, statement)
    except (OSError, urllib.error.URLError) as error:
        print(f"archive: {error}; tried again later", flush=True)
        return 0
    ops.store_json(path, {"until": until.isoformat()})
    return len(todo)


def size_mb(path: Path) -> float:
    """The disk space of a directory as du gives it: what is allocated, which for a write-ahead log is more
    than what is written."""
    blocks = 0
    for file in Path(path).rglob("*"):
        try:
            blocks += file.lstat().st_blocks
        except OSError:  # YAMCS deletes its files as it goes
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
        if size_mb(self.data_dir) <= self.context.archive_restart_mb:
            return False
        self.last = now
        return True
