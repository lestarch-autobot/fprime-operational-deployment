"""Scheduling of flight activity from the pass plan of fprime-link-emulator.

The ground keeps a copy of both scheduler tables of the deployment (the pass scheduler `seqScheduler` and the
collection scheduler `collectScheduler`) in a state file. Each morning it writes the source of the morning sequence
from that copy: one `SET_ROW` per row of the coming days, at a row index chosen on the ground, and a `SAVE_TABLE`
of each scheduler at the end. Flight software cannot tell a sequence which rows are free, so the copy on the ground
is the only record of them; `DUMP_TABLE` is the check against it.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

STATE_VERSION = 1
# Rows of each table (instances.fpp) and the rows the ground never rewrites
TABLES = {
    "pass": {"scheduler": "seqScheduler", "rows": 64, "reserved": 1},
    "collect": {"scheduler": "collectScheduler", "rows": 16, "reserved": 0},
}
PASS_KINDS = ("morning", "short", "evening")
# A pass name is written into the source of the morning sequence
NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")
# Sequence run at the start of a pass, by kind. The morning pass sends no stored data
START_SEQUENCE = {"morning": "pass_open.wasm", "short": "pass_start.wasm", "evening": "pass_start.wasm"}
END_SEQUENCE = "pass_end.wasm"
COLLECT_SEQUENCE = "timelapse.wasm"
BURST_SEQUENCE = "burst.wasm"
# Sequence of an activity outside the passes that names none: a series of photos
ACTIVITY_SEQUENCE = "photos.wasm"


class PlanError(Exception):
    """A pass plan, state file or request that gives no valid morning sequence"""


@dataclass(frozen=True)
class Timing:
    """Margins between the pass plan and the rows of the flight tables, in seconds."""

    start_delay_s: int = 5  # the link is opened this long after the pass starts
    end_lead_s: int = 15  # the end sequence starts this long before the planned end of the pass
    not_before_s: int = 120  # a row due sooner than this after the morning sequence runs is not written
    burst_delay_s: int = 120  # a burst in a pass starts this long after the pass: the catalog is sending

    def __post_init__(self) -> None:
        if self.start_delay_s < 0 or self.not_before_s < 0:
            raise PlanError("start_delay_s and not_before_s must not be negative")
        if self.burst_delay_s <= self.start_delay_s:
            raise PlanError("burst_delay_s must be above start_delay_s: the burst follows the start of the catalog")
        if self.end_lead_s <= 0:
            raise PlanError("end_lead_s must be above 0: the end sequence closes the link before the pass ends")


@dataclass(frozen=True)
class Activity:
    """One row the flight tables must hold."""

    table: str
    name: str  # unique and stable: a rerun finds its row by it
    due: int  # seconds of the Unix epoch
    file: str


def load_passes(path: Path) -> tuple[list[dict], ZoneInfo]:
    """The passes of a pass plan, in order, with `start` and `end` as aware datetimes, and its time zone."""
    document = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("pass_plan") != 1:
        raise PlanError(f"{path}: not a pass plan of version 1")
    passes = []
    try:
        zone = ZoneInfo(document["timezone"])
        for item in document["passes"]:
            start = dt.datetime.fromisoformat(str(item["start"]))
            end = dt.datetime.fromisoformat(str(item["end"]))
            if start.tzinfo is None or end.tzinfo is None or end <= start:
                raise PlanError(f"{path}: pass {item.get('name')!r} needs start before end, with UTC offsets")
            if item["kind"] not in PASS_KINDS:
                raise PlanError(f"{path}: pass {item.get('name')!r} has kind {item['kind']!r}")
            if not isinstance(item["name"], str) or not NAME.fullmatch(item["name"]):
                raise PlanError(f"{path}: pass name {item['name']!r} is not letters, digits, '.', '_' and '-'")
            loop = item.get("loop", "open")
            radio_end = item.get("radio_end")
            if radio_end is not None:
                radio_end = dt.datetime.fromisoformat(str(radio_end))
            passes.append(
                {"name": item["name"], "kind": item["kind"], "start": start, "end": end, "loop": loop,
                 "radio_end": radio_end, "disturbance": item.get("disturbance")}
            )
    except (KeyError, TypeError, ValueError) as error:
        raise PlanError(f"{path}: {error}") from None
    names = [item["name"] for item in passes]
    if len(set(names)) != len(names):
        raise PlanError(f"{path}: pass names are not unique")
    passes.sort(key=lambda item: item["start"])
    for before, after in zip(passes, passes[1:]):
        if after["start"] < before["end"]:
            raise PlanError(f"{path}: pass {after['name']} starts before {before['name']} ends")
    return passes, zone


def load_activities(path: Path | None) -> list[dict]:
    """The activities of a run that are not passes, in order, with `start` and `end` as aware datetimes.

    The file is a JSON list of {name, start, end, sequence}; `sequence` is optional. An activity is run by the
    collection scheduler at `start` and opens no link. It may lie inside a pass or outside every pass."""
    if path is None:
        return []
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
        found = []
        for item in document:
            start = dt.datetime.fromisoformat(str(item["start"]))
            end = dt.datetime.fromisoformat(str(item["end"]))
            sequence = item.get("sequence", ACTIVITY_SEQUENCE)
            if start.tzinfo is None or end.tzinfo is None or end <= start:
                raise PlanError(f"{path}: activity {item.get('name')!r} needs start before end, with UTC offsets")
            if not isinstance(item["name"], str) or not NAME.fullmatch(item["name"]):
                raise PlanError(f"{path}: activity name {item['name']!r} is not letters, digits, '.', '_' and '-'")
            if not isinstance(sequence, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}\.wasm", sequence):
                raise PlanError(f"{path}: activity {item['name']} has sequence {sequence!r}")
            found.append({"name": item["name"], "start": start, "end": end, "sequence": sequence})
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise PlanError(f"{path}: {error}") from None
    if len({item["name"] for item in found}) != len(found):
        raise PlanError(f"{path}: activity names are not unique")
    return sorted(found, key=lambda item: item["start"])


TIDY_SEQUENCE = "ops_tidy.wasm"


def tidy_activities(passes: list[dict], delay_s: int | None) -> list[dict]:
    """A catalog tidy `delay_s` after each morning pass ends, as activities of the collection table. The tidy
    forgets the products already sent and builds the catalog again, so the record of sent products does not
    fill. It needs the link closed and no other build near it: a morning pass followed sooner than twice
    the delay by another pass gets none."""
    if delay_s is None:
        return []
    found = []
    for item in passes:
        if item["kind"] != "morning":
            continue
        start = item["end"] + dt.timedelta(seconds=delay_s)
        later = [other["start"] for other in passes if other["start"] > item["start"]]
        if later and later[0] < start + dt.timedelta(seconds=delay_s):
            continue
        found.append(
            {"name": item["name"] + "-tidy", "start": start, "end": start + dt.timedelta(seconds=1),
             "sequence": TIDY_SEQUENCE}
        )
    return found


def wake_windows(passes: list[dict], extra: list[dict], lead_s: int, tail_s: int) -> list[tuple[dt.datetime, dt.datetime]]:
    """When a device that is on only around its activities is on: from `lead_s` before each pass and activity
    to `tail_s` after it. Windows that touch are one window."""
    spans = sorted(
        (item["start"] - dt.timedelta(seconds=lead_s), item["end"] + dt.timedelta(seconds=tail_s))
        for item in [*passes, *extra]
    )
    windows: list[tuple[dt.datetime, dt.datetime]] = []
    for start, end in spans:
        if windows and start <= windows[-1][1]:
            windows[-1] = (windows[-1][0], max(windows[-1][1], end))
        else:
            windows.append((start, end))
    return windows


def activities(
    passes: list[dict],
    zone: ZoneInfo,
    day: dt.date,
    days: int,
    collect_at: list[dt.time],
    timing: Timing,
    bursts: bool = False,
    sequence_dir: str = "",
    extra: list[dict] = (),
    until: dt.datetime | None = None,
    awake: list[tuple[dt.datetime, dt.datetime]] | None = None,
    morning_downlink: bool = False,
) -> list[Activity]:
    """The rows of `days` days from `day`: a start and an end row per pass, and a row per collection run.

    With `bursts`, each day also has a burst of data products while the catalog is sent (in the evening
    pass) and one while the link is closed (midway between the morning pass and the pass after it).
    `sequence_dir` is where the sequences of the rows are on board, such as "uplink/" when the ground stages them.

    `extra` are the activities that are not passes: a row of the collection table each. With `until`, passes
    and activities that start at or after it get no row: the table is written as far as the next patch can
    be relied on, not by calendar days. `awake` are the times the flight software is on: a row due outside
    them is not written, since nothing would run it. With `morning_downlink` the morning pass sends the
    stored data as every other pass does.
    """
    if sequence_dir and not re.fullmatch(r"[A-Za-z0-9._-]+/", sequence_dir):
        raise PlanError(f"sequence directory {sequence_dir!r}: expected one directory name and a '/'")
    last = day + dt.timedelta(days=days)
    collect_at = sorted(set(collect_at))
    if days * len(collect_at) > TABLES["collect"]["rows"]:
        raise PlanError(f"{days} days of {len(collect_at)} collection runs exceed table collect")
    wanted = []
    for item in passes:
        local = item["start"].astimezone(zone).date()
        if not day <= local < last or (until is not None and item["start"] >= until):
            continue
        start = int(item["start"].timestamp()) + timing.start_delay_s
        end = int(item["end"].timestamp()) - timing.end_lead_s
        if end <= start:
            raise PlanError(f"pass {item['name']} is shorter than the start delay and the end lead")
        opening = START_SEQUENCE["short" if morning_downlink else item["kind"]]
        wanted.append(Activity("pass", item["name"] + "-start", start, sequence_dir + opening))
        wanted.append(Activity("pass", item["name"] + "-end", end, sequence_dir + END_SEQUENCE))
        if not bursts:
            continue
        if item["kind"] == "evening":
            due = int(item["start"].timestamp()) + timing.burst_delay_s
            if due < end:  # a pass that ends before its burst has none: its start and end rows matter more
                wanted.append(Activity("pass", item["name"] + "-burst", due, sequence_dir + BURST_SEQUENCE))
        elif item["kind"] == "morning":
            later = [other["start"] for other in passes if other["start"] > item["start"]]
            if later:
                due = (int(item["end"].timestamp()) + int(later[0].timestamp())) // 2
                wanted.append(Activity("pass", item["name"] + "-gap-burst", due, sequence_dir + BURST_SEQUENCE))
    for offset in range(days):
        date = day + dt.timedelta(days=offset)
        for at in collect_at:
            due = dt.datetime.combine(date, at, tzinfo=zone)
            if due.astimezone(dt.timezone.utc).astimezone(zone).replace(tzinfo=None) != due.replace(tzinfo=None):
                raise PlanError(f"collection run at {at:%H:%M} does not exist on {date}: the clocks change")
            wanted.append(
                Activity("collect", f"{date.isoformat()}-collect-{at:%H%M}", int(due.timestamp()), sequence_dir + COLLECT_SEQUENCE)
            )
    for item in extra:
        if day <= item["start"].astimezone(zone).date() < last and (until is None or item["start"] < until):
            wanted.append(Activity("collect", item["name"], int(item["start"].timestamp()), sequence_dir + item["sequence"]))
    if awake is not None:
        spans = [(int(start.timestamp()), int(end.timestamp())) for start, end in awake]
        wanted = [item for item in wanted if any(start <= item.due < end for start, end in spans)]
    if sum(item.table == "collect" for item in wanted) > TABLES["collect"]["rows"]:
        raise PlanError(f"{sum(item.table == 'collect' for item in wanted)} collection rows exceed table collect")
    return sorted(wanted, key=lambda item: (item.table, item.due))


def empty_state() -> dict:
    return {"version": STATE_VERSION, "tables": {name: {} for name in TABLES}}


def load_state(path: Path) -> dict:
    """The ground copy of the tables: for each table, row index to {name, due, file}, and withdrawn when the row
    is to be disabled on board."""
    path = Path(path)
    if not path.exists():
        return empty_state()
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        if state["version"] != STATE_VERSION or set(state["tables"]) != set(TABLES):
            raise PlanError(f"{path}: not a state file of version {STATE_VERSION}")
        for name, rows in state["tables"].items():
            for index, row in rows.items():
                if not TABLES[name]["reserved"] <= int(index) < TABLES[name]["rows"]:
                    raise PlanError(f"{path}: row {index} is outside table {name}")
                if not {"name", "due", "file"} <= set(row):
                    raise PlanError(f"{path}: row {index} of table {name} is incomplete")
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise PlanError(f"{path}: {error}") from None
    return state


def withdraw(state: dict, wanted: list[Activity], now: int, first: int, last: int) -> list[tuple[int, Activity]]:
    """Mark as withdrawn in `state` the rows due from `first` to `last` that are still to come and are no longer
    wanted (the plan or the collection times changed); returns every withdrawn row still to come as (row index,
    activity) to disable on board.

    A withdrawn row stays in the state until its row is given to another activity, so each sequence generated
    before its time repeats the disable: a rerun, or a morning whose sequence never ran, loses none. Rows after
    `last` are left alone: planning fewer days does not withdraw the later days.
    """
    names = {(item.table, item.name) for item in wanted}
    gone = []
    for name, table in state["tables"].items():
        for index, row in table.items():
            if max(now, first) <= row["due"] < last and (name, row["name"]) not in names:
                row["withdrawn"] = True
            elif (name, row["name"]) in names:
                row.pop("withdrawn", None)  # wanted again: the row on board is not disabled
            if row.get("withdrawn") and row["due"] >= now:
                gone.append((int(index), Activity(name, row["name"], row["due"], row["file"])))
    return sorted(gone, key=lambda item: (item[1].table, item[0]))


def assign(state: dict, wanted: list[Activity], now: int, timing: Timing) -> list[tuple[int, Activity]]:
    """Give each activity a row and record it in `state`; returns (row index, activity) in table and time order.

    An activity the state already holds keeps its row, so a rerun of a morning writes the same rows. A new one
    takes an empty row, else a withdrawn row, else the row whose time passed longest ago: the table is used as a
    circular buffer. A row still to come and not withdrawn is never taken.
    """
    writes = []
    for item in wanted:
        if item.due < now + timing.not_before_s:
            continue  # the scheduler skips a row found late; such a row was written on an earlier day
        table = state["tables"][item.table]
        limits = TABLES[item.table]
        held = [index for index, row in table.items() if row["name"] == item.name]
        if held:
            index = held[0]
        else:
            free = [str(i) for i in range(limits["reserved"], limits["rows"]) if str(i) not in table]
            withdrawn = sorted(int(i) for i, row in table.items() if row.get("withdrawn"))
            past = sorted((row["due"], int(i)) for i, row in table.items() if row["due"] < now)
            if free:
                index = free[0]
            elif withdrawn:
                index = str(withdrawn[0])
            elif past:
                index = str(past[0][1])
            else:
                raise PlanError(f"table {item.table}: no free row for {item.name}; all {limits['rows']} are to come")
        table[index] = {"name": item.name, "due": item.due, "file": item.file}
        writes.append((int(index), item))
    return writes


def sequence_source(
    writes: list[tuple[int, Activity]], title: str, gone: list[tuple[int, Activity]] = (), table: str | None = None
) -> str:
    """Rust source of the morning sequence: a SET_ROW_ENABLED(DISABLED) per withdrawn row, a SET_ROW per write,
    then SAVE_TABLE of each scheduler changed. With `table`, the rows of that table only."""
    if table is not None:
        writes = [(index, item) for index, item in writes if item.table == table]
        gone = [(index, item) for index, item in gone if item.table == table]
    lines = [
        f"//! Morning sequence of {title}: writes the rows of the coming days into the scheduler tables and saves",
        "//! each table it changed. Generated by `fprime-operational-ground plan-morning`; do not edit.",
        "//!",
        "//! Flight rule: every morning sequence ends with SAVE_TABLE. SET_ROW changes the table in memory only, so",
        "//! without the save a restart loses the passes.",
        "",
        "#![no_std]",
        "#![no_main]",
        "",
        "use operational_sequences::*;",
        "",
        "fn at(seconds: u32) -> Dict::Fw::TimeValue {",
        "    Dict::Fw::TimeValue { timeBase: Dict::TimeBase::TB_WORKSTATION_TIME, timeContext: 0, seconds, useconds: 0 }",
        "}",
        "",
        "#[fprime_main]",
        "pub fn main() {",
        "    // A command that fails stops the sequence before the save; running it again writes the same rows",
        "    set_fail_mode(FailMode::Checked);",
        "",
    ]
    tables = []
    for index, item in gone:
        if item.table not in tables:
            tables.append(item.table)
        lines.append(f"    // {item.name} is no longer planned")
        lines.append(
            f"    Operational.{TABLES[item.table]['scheduler']}.SET_ROW_ENABLED({index}, Dict::Fw::Enabled::DISABLED);"
        )
    for index, item in writes:
        if item.table not in tables:
            tables.append(item.table)
        scheduler = TABLES[item.table]["scheduler"]
        when = dt.datetime.fromtimestamp(item.due, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        lines.append(f"    // {item.name}, {when}")
        lines.append(
            f"    Operational.{scheduler}.SET_ROW({index}, at({item.due}), TimeMode::ABSOLUTE, "
            f'"{item.file}".into(), BusyPolicy::WAIT_FOR_RUNNING);'
        )
    lines.append("")
    for table in tables:
        lines.append(f"    Operational.{TABLES[table]['scheduler']}.SAVE_TABLE();")
    lines.append(
        f'    messagef!(ActivityHigh, "morning: {{}} rows written, {{}} disabled, tables saved", '
        f"{len(writes)}u32, {len(gone)}u32);"
    )
    lines.append("}")
    return "\n".join(lines) + "\n"


def sources_by_table(
    writes: list[tuple[int, Activity]], title: str, gone: list[tuple[int, Activity]] = ()
) -> dict[str, str]:
    """One morning sequence per table that changes: the passes and the collection runs are patched apart."""
    changed = {item.table for _, item in [*writes, *gone]}
    return {table: sequence_source(writes, title, gone, table) for table in TABLES if table in changed}


def _start(item: dict) -> dt.datetime:
    return dt.datetime.fromisoformat(str(item["start"]))


def added_passes(before: dict, plan: dict) -> list[dict]:
    """Passes of the plan `before` that the generator did not give, from the first day of `plan` on."""
    generated = {item["name"] for item in plan["passes"]}
    first = min((_start(item) for item in plan["passes"]), default=None)
    return [
        item
        for item in before.get("passes") or []
        if item["name"] not in generated and first is not None and _start(item).date() >= first.date()
    ]


def extend_plan(path: Path, first_day: dt.date, days: int, seed: int, timezone: str) -> dict:
    """Write the pass plan of `days` days from `first_day` with the generator of fprime-link-emulator.

    A plan already at `path` gives its seed, time zone and rules, so a day planned before is planned the same
    again: the passes of a day follow from the day and the seed alone. The day before `first_day` stays in
    the plan: a pass of it that is still to come, or that went by with the conductor down, is not lost.
    A pass added to the plan by hand stays from the day before `first_day` on; it may not overlap a
    generated pass (the emulator refuses such a plan).
    """
    from fprime_link_emulator import passplan
    from fprime_link_emulator.errors import ConfigError

    rules = before = None
    path = Path(path)
    try:
        if path.exists():
            before = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(before, dict) or before.get("pass_plan") != 1:
                raise PlanError(f"{path}: not a pass plan of version 1")
            seed, timezone = before.get("seed", seed), before.get("timezone", timezone)
            if before.get("rules") is not None:
                rules = passplan.Rules.from_dict(before["rules"])
        plan = passplan.generate(first_day - dt.timedelta(days=1), days + 1, seed, timezone, rules)
        if before is not None:
            # A pass the operator added by hand (a name the generator does not give) stays, like the days
            plan["passes"] = sorted([*plan["passes"], *added_passes(before, plan)], key=_start)
    except ConfigError as error:
        raise PlanError(f"{path}: {error}") from None
    temporary = Path(str(path) + ".tmp")
    temporary.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    return plan


def plan_morning(
    plan: Path,
    state_path: Path,
    day: dt.date,
    days: int,
    collect_at: list[dt.time],
    timing: Timing,
    now: int | None = None,
    bursts: bool = False,
    sequence_dir: str = "",
    extra: list[dict] = (),
    horizon_s: int | None = None,
    awake: list[tuple[dt.datetime, dt.datetime]] | None = None,
    morning_downlink: bool = False,
) -> tuple[str, list[tuple[int, Activity]], dict, list[tuple[int, Activity]]]:
    """Source of the morning sequence of `day`, its writes, the state after them (not yet stored), and the rows
    it disables.

    `now` is when the sequence will run, by default the start of the morning pass of `day`. With `horizon_s`
    the rows reach that long after `now` and no further, whatever `days` says: for days shorter than a
    calendar day. `extra`, `awake` and `morning_downlink` are those of `activities`.
    """
    if days < 1:
        raise PlanError("days must be at least 1")
    passes, zone = load_passes(plan)
    if now is None:
        mornings = [p for p in passes if p["kind"] == "morning" and p["start"].astimezone(zone).date() == day]
        if not mornings:
            raise PlanError(f"{plan}: no morning pass on {day}; give the time the sequence will run")
        now = int(mornings[0]["start"].timestamp())
    state = load_state(state_path)
    until = None
    if horizon_s is not None:
        until = dt.datetime.fromtimestamp(now + horizon_s, dt.timezone.utc)
        days = (until.astimezone(zone).date() - day).days + 1
    wanted = activities(
        passes, zone, day, days, collect_at or [], timing, bursts, sequence_dir, extra, until, awake, morning_downlink
    )
    first, last = (
        int(dt.datetime.combine(date, dt.time(), tzinfo=zone).timestamp())
        for date in (day, day + dt.timedelta(days=days))
    )
    if horizon_s is not None:
        last = now + horizon_s
    withdraw(state, wanted, now, first, last)
    writes = assign(state, wanted, now, timing)
    # after the writes: a withdrawn row given to a new activity is written, not disabled
    gone = withdraw(state, wanted, now, first, last)
    if not writes:
        raise PlanError(f"no row of {day} and the {days - 1} days after it is still to come")
    return sequence_source(writes, day.isoformat(), gone), writes, state, gone


def store_state(path: Path, state: dict) -> None:
    ordered = {name: dict(sorted(rows.items(), key=lambda kv: int(kv[0]))) for name, rows in state["tables"].items()}
    text = json.dumps({"version": STATE_VERSION, "tables": ordered}, indent=2) + "\n"
    temporary = Path(str(path) + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def listing(writes: list[tuple[int, Activity]], zone: ZoneInfo) -> str:
    """The writes as a table for the operator."""
    rows = [f"{'table':8} {'row':>3}  {'due (local)':19}  {'sequence':16} activity"]
    for index, item in writes:
        local = dt.datetime.fromtimestamp(item.due, zone).strftime("%Y-%m-%d %H:%M:%S")
        rows.append(f"{item.table:8} {index:>3}  {local:19}  {item.file:16} {item.name}")
    return "\n".join(rows)
