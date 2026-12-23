"""The soak report of a conducted run: what the repeating soak job publishes, and its verdict.

Reads only the record of the run (passes.jsonl): the tests of the passes have already scanned the realtime
and the recorded events. The run fails on a pass that failed or was missed, and when the conductor is silent.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

from . import records as record_files


# Seconds after the end of a pass before its missing record fails the run: its test ends shortly after it
UNRECORDED_AFTER_S = 900


def unrecorded(run_dir: Path, plan: Path, records: list[dict], now: dt.datetime) -> list[str]:
    """Passes of the plan (JSON) that ended since the conductor first started and have no record: the
    conductor is down, or did not come back to them."""
    born = record_files.load_json(Path(run_dir) / "conductor.json", None)
    if born is None:
        return []
    try:
        document = json.loads(Path(plan).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return [f"the plan cannot be read: {error}"]
    first_start = dt.datetime.fromisoformat(born["first_start"])
    named = {record["pass"] for record in records if record["verdict"] != "stopped"}
    late = now - dt.timedelta(seconds=UNRECORDED_AFTER_S)
    if born.get("stopped"):  # a conductor stopped on purpose owes no record of what came after
        late = min(late, dt.datetime.fromisoformat(born["stopped"]))
    return [
        f"{item['name']}: ended without a record"
        for item in document.get("passes", [])
        if item["name"] not in named and first_start < dt.datetime.fromisoformat(item["end"]) <= late
    ]


def morning_to_come(plan, now: dt.datetime) -> bool:
    try:
        passes = json.loads(Path(plan).read_text(encoding="utf-8")).get("passes", [])
    except (OSError, ValueError, TypeError):
        return False
    return any(item["kind"] == "morning" and dt.datetime.fromisoformat(item["end"]) > now for item in passes)


def build(
    run_dir: Path, now: dt.datetime | None = None, stale_after_s: float | None = None, plan: Path | None = None
) -> dict:
    """Summary of the run. With `stale_after_s`, a newest record older than that fails the run: the conductor
    has stopped, or the flight software no longer gives it a pass to finish. With `plan`, so does a pass
    that ended without a record; by default the plan is the one the conductor named. A restart of the flight
    software fails the run. A conductor stopped on purpose is stated, and its silence is not a failure."""
    now = now or dt.datetime.now(dt.timezone.utc)
    records = record_files.read_records(run_dir)
    born = record_files.load_json(Path(run_dir) / "conductor.json", None) or {}
    stopped = born.get("stopped")
    plan = plan or born.get("plan")
    failures, events = [], {}
    files = invalid = restarts = 0
    for record in records:
        observed = record.get("observed") or {}
        files += observed.get("files", 0)
        invalid += len(observed.get("invalid", []))
        before, count = observed.get("boot_count_before"), observed.get("boot_count")
        if before is not None and count is not None and count != before and not observed.get("wakes"):
            restarts += 1
            failures.append(f"{record['pass']}: the flight software restarted (start count {before} to {count})")
        for name, count in (observed.get("events") or {}).items():
            events[name] = events.get(name, 0) + count
        if record["verdict"] not in ("pass", "stopped", "waiting"):
            failures.append(f"{record['pass']}: {record['verdict']}")
    newest = max((record["finished"] for record in records), default=None)
    if stale_after_s is not None and not stopped:
        # Before the first record, the start of the conductor is the last sign of it
        latest = newest or born.get("first_start")
        age = None if latest is None else (now - dt.datetime.fromisoformat(latest)).total_seconds()
        if age is None:
            failures.append("no conductor and no pass on record")
        elif age > stale_after_s:
            failures.append(f"nothing on record for {age / 3600:.1f} h: conductor silent")
    if plan is not None:
        failures += unrecorded(run_dir, Path(plan), records, now)
    if records and all(record["verdict"] in ("stopped", "waiting") for record in records):
        # Not while the first morning test is still to come: a run set up in the afternoon waits for it
        if not morning_to_come(plan, now):
            failures.append("no pass has been judged")
    days = sorted({record["start"][:10] for record in records})
    return {
        "generated": now.isoformat(),
        "verdict": "fail" if failures else "pass",
        "failures": failures,
        "days": len(days),
        "passes": len(records),
        "passed": sum(record["verdict"] == "pass" for record in records),
        "failed": sum(record["verdict"] == "fail" for record in records),
        "missed": sum(record["verdict"] == "missed" for record in records),
        # Not judged: a test ended by a stop of the conductor, a data pass before the first morning test
        "stopped": sum(record["verdict"] == "stopped" for record in records),
        "waiting": sum(record["verdict"] == "waiting" for record in records),
        "passes_without_recorded_events": sum(
            (record.get("observed") or {}).get("event_containers") == 0 for record in records
        ),
        "conductor_stopped": stopped,
        "files": files,
        "invalid_files": invalid,
        "restarts": restarts,
        "events": dict(sorted(events.items())),
        "newest_record": newest,
    }


def markdown(summary: dict, records: list[dict], last: int = 20) -> str:
    lines = [
        f"## Operational soak: {summary['verdict'].upper()}",
        "",
        "| Days | Records | Passed | Failed | Missed | Not judged | Files down | Invalid files | Restarts |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        f"| {summary['days']} | {summary['passes']} | {summary['passed']} | {summary['failed']} | "
        f"{summary['missed']} | {summary['stopped'] + summary['waiting']} | {summary['files']} | "
        f"{summary['invalid_files']} | {summary['restarts']} |",
        "",
    ]
    if summary["conductor_stopped"]:
        lines += [f"**The conductor was stopped at {summary['conductor_stopped']}: nothing is conducted.**", ""]
    if summary["stopped"] or summary["waiting"]:
        lines += [
            f"Not judged: {summary['stopped']} tests ended by a stop of the conductor, {summary['waiting']} data "
            "passes before the first morning test of the run.",
            "",
        ]
    if summary["failures"]:
        lines += ["### Failures", ""] + [f"- {item}" for item in summary["failures"]] + [""]
    if summary["events"]:
        lines += ["### FATAL and WARNING_HI events seen", "", "| Event | Count |", "| --- | --- |"]
        lines += [f"| {name} | {count} |" for name, count in summary["events"].items()] + [""]
    lines += [f"### Last {min(last, len(records))} passes", "", "| Pass | Kind | Loop | Verdict | Files |",
              "| --- | --- | --- | --- | --- |"]
    for record in records[-last:]:
        observed = record.get("observed") or {}
        lines.append(
            f"| {record['pass']} | {record['kind']} | {record['loop']} | {record['verdict']} | "
            f"{observed.get('files', '')} |"
        )
    return "\n".join(lines) + "\n"


def write(run_dir: Path, stale_after_s: float | None = None, plan: Path | None = None) -> dict:
    summary = build(run_dir, stale_after_s=stale_after_s, plan=plan)
    record_files.store_json(Path(run_dir) / "summary.json", summary)
    text = markdown(summary, record_files.read_records(run_dir))
    temporary = Path(run_dir) / f"summary.md.{os.getpid()}.tmp"
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(Path(run_dir) / "summary.md")
    return summary


def main(argv: list[str] | None = None) -> int:
    """Write and print the report of a run directory; exit 1 when the run fails."""
    import argparse

    parser = argparse.ArgumentParser(prog="python -m fprime_operational_ground.report", description=main.__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--stale-hours", type=float, help="fail when the newest pass record is older")
    parser.add_argument("--plan", type=Path, help="pass plan (JSON), by default the one the conductor named")
    args = parser.parse_args(argv)
    summary = write(args.run_dir, None if args.stale_hours is None else args.stale_hours * 3600, args.plan)
    print((args.run_dir / "summary.md").read_text(encoding="utf-8"))
    return 0 if summary["verdict"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
