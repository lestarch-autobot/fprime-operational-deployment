"""A conducted run: its context, the record of its passes and the state the ground keeps between them.

The run directory holds
  passes.jsonl        one line per pass run, appended by the conductor
  results/<pass>.json what the test of the pass observed, and <pass>.xml, its JUnit report
  ground-state.json   start count last seen, sequences staged on board, products already fetched
  products/           the data products downlinked, as files
  summary.json, .md   the soak report, rewritten after every pass
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path

from . import opsplan
from fprime_link_emulator.conduct.records import append_record, load_json, read_records, store_json  # noqa: F401

# Sequences the scheduler rows run, staged on board by the morning test (opsplan: START, END, BURST, COLLECT)
STAGED = ("pass_open.wasm", "pass_start.wasm", "pass_end.wasm", "burst.wasm", "timelapse.wasm", "photos.wasm",
          "ops_tidy.wasm")
MORNING = {"pass": "morning_pass", "collect": "morning_collect"}


class ContextError(Exception):
    """The context file of a run is not usable."""


# What of the YAMCS archive can be deleted: the name in a context, and its table (each keyed by gentime)
ARCHIVE_TABLES = ("telemetry", "events", "parameters", "commands")


@dataclasses.dataclass(frozen=True)
class Context:
    """Where a run keeps its files and how it plans. Paths are absolute or relative to the context file."""

    run_dir: Path
    plan: Path  # pass plan read by the emulator, the planner and the conductor
    tables: Path  # the copy of both scheduler tables (opsplan state)
    dictionary: Path
    seq_dir: Path  # the Rust workspace of the sequences (Operational/OperationalDeployment/seq)
    known_warnings: Path
    link_config: Path | None = None  # emulator profile: gives the light time
    generate: bool = True  # plan further days with the emulator's generator; false keeps a plan written by hand
    days: int = 3  # days planned and scheduled ahead, today included
    seed: int = 0
    timezone: str = "UTC"
    collect_at: tuple[str, ...] = ("12:00",)  # local times of the collection runs
    bursts: bool = True
    sequence_dir: str = "uplink/"  # where CfdpManager puts an uplinked file (rx_dir), from the working directory
    yamcs: str = "localhost:8090"
    instance: str = "fprime-project"
    control: str = "127.0.0.1:50100"  # control endpoint of the link emulator
    start_delay_s: int = 5
    end_lead_s: int = 15
    burst_delay_s: int = 120
    morning_lead_s: int = 240  # the morning test starts this long before its pass: it plans and builds first
    pass_lead_s: int = 30
    # A device that is on only around its activities (see README.md, "Wake mode")
    activities: Path | None = None  # activities that are not passes: JSON list of {name, start, end, sequence}
    horizon_h: float | None = None  # a morning writes the rows of this many hours, not of `days` calendar days
    morning_downlink: bool = False  # the morning pass also sends the stored data
    power_on: tuple[str, ...] | None = None  # command that starts the flight software; safe to repeat
    power_off: tuple[str, ...] | None = None  # command that stops it; safe to repeat
    wake_lead_s: int = 90  # on this long before a pass or activity
    wake_tail_s: int = 30  # off this long after it
    # Of a soak with light stress and cleanup (soak/stress-context.json); see the conducted runs of
    # fprime-link-emulator for each
    stress: Path | None = None  # rules of the seeded stress plan, which then keeps the plan; needs generate false
    disturbances: dict | None = None  # name of a disturbance of the plan to {command, after, at_s, at_fraction, restarts}
    sample: tuple[str, ...] | None = None  # command that prints the resource sample of a pass as JSON
    trend_rules: Path | None = None  # what the report says of the growth of each sampled value
    tidy_delay_s: int | None = None  # a catalog tidy this long after each morning pass; none without it
    test_timeout_s: int | None = None  # a test still running this long after its pass ended is stopped
    keep_archive_h: int | None = None  # rows of the YAMCS archive are deleted after this long, but around a pass that did not pass
    archive_tables: tuple[str, ...] = ARCHIVE_TABLES  # what keep_archive_h deletes: every kind unless named
    archive_restart_mb: int | None = None  # fprime-yamcs is started again, at most daily, when yamcs-data is larger
    keep_results_h: int | None = None  # ground logs of a pass that passed are deleted after this long; kept without it

    @classmethod
    def load(cls, path: Path) -> Context:
        path = Path(path).resolve()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ContextError(f"{path}: {error}") from None
        names = {field.name: field for field in dataclasses.fields(cls)}
        unknown = sorted(set(data) - set(names))
        if not isinstance(data, dict) or unknown:
            raise ContextError(f"{path}: unknown entries {unknown}")
        values = {}
        for key, value in data.items():
            if names[key].type.startswith("Path"):  # also "Path | None"
                value = None if value is None else (path.parent / value).resolve()
            elif key in ("collect_at", "power_on", "power_off", "sample", "archive_tables") and isinstance(value, list):
                value = tuple(str(word).replace("{here}", str(path.parent)) for word in value)
            elif key == "disturbances" and value is not None:
                value = cls._disturbances(path, value)
            values[key] = value
        try:
            context = cls(**values)
        except TypeError as error:
            raise ContextError(f"{path}: {error}") from None
        if context.days < 1:
            raise ContextError(f"{path}: days must be at least 1")
        if (context.power_on is None) != (context.power_off is None):
            raise ContextError(f"{path}: power_on and power_off are given together")
        if context.stress is not None and context.generate:
            raise ContextError(f"{path}: stress keeps the plan: generate must be false")
        if context.horizon_h is not None and context.horizon_h <= 0:
            raise ContextError(f"{path}: horizon_h must be above 0")
        for name in ("tidy_delay_s", "test_timeout_s", "keep_results_h", "keep_archive_h", "archive_restart_mb"):
            value = getattr(context, name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value <= 0):
                raise ContextError(f"{path}: {name} must be a whole number above 0")
        if not isinstance(context.archive_tables, tuple):
            raise ContextError(f"{path}: archive_tables is a list of {list(ARCHIVE_TABLES)}")
        unknown = [name for name in context.archive_tables if name not in ARCHIVE_TABLES]
        if unknown or len(set(context.archive_tables)) != len(context.archive_tables):
            raise ContextError(f"{path}: archive_tables holds each of {list(ARCHIVE_TABLES)} at most once")
        for name in ("stress", "trend_rules"):
            if getattr(context, name) is not None and not getattr(context, name).is_file():
                raise ContextError(f"{path}: {name}: no file {getattr(context, name)}")
        return context

    @staticmethod
    def _disturbances(path: Path, value) -> dict:
        allowed = {"command", "after", "at_s", "at_fraction", "restarts"}
        if not isinstance(value, dict) or not all(isinstance(entry, dict) and set(entry) <= allowed for entry in value.values()):
            raise ContextError(f"{path}: disturbances: each name holds only {sorted(allowed)}")
        found = {}
        for name, entry in value.items():
            entry = dict(entry)
            for key in ("command", "after"):
                if entry.get(key) is not None:
                    if not isinstance(entry[key], list) or not entry[key]:
                        raise ContextError(f"{path}: disturbances.{name}.{key}: expected a command as a list")
                    entry[key] = tuple(str(word).replace("{here}", str(path.parent)) for word in entry[key])
            fraction = entry.get("at_fraction")
            if fraction is not None and (isinstance(fraction, bool) or not isinstance(fraction, (int, float)) or not 0 <= fraction <= 1):
                raise ContextError(f"{path}: disturbances.{name}.at_fraction: expected a number from 0 to 1")
            if fraction is not None and entry.get("at_s") is not None:
                raise ContextError(f"{path}: disturbances.{name}: at_s or at_fraction, not both")
            if not isinstance(entry.get("restarts", False), bool):
                raise ContextError(f"{path}: disturbances.{name}.restarts: expected true or false")
            found[str(name)] = entry
        return found

    @property
    def wakes(self) -> bool:
        """The conductor switches the flight software on and off: a new start count each pass is expected."""
        return self.power_on is not None

    def awake(self) -> list | None:
        """The times the flight software is on, or None when it is always on."""
        if not self.wakes:
            return None
        passes, _ = opsplan.load_passes(self.plan)
        return opsplan.wake_windows(
            passes, opsplan.load_activities(self.activities), self.wake_lead_s, self.wake_tail_s
        )

    def timing(self) -> opsplan.Timing:
        return opsplan.Timing(
            start_delay_s=self.start_delay_s, end_lead_s=self.end_lead_s, burst_delay_s=self.burst_delay_s
        )

    def collect_times(self) -> list[dt.time]:
        return [dt.datetime.strptime(text, "%H:%M").time() for text in self.collect_at]

    @property
    def results(self) -> Path:
        return self.run_dir / "results"

    @property
    def products(self) -> Path:
        return self.run_dir / "products"


class GroundState:
    """What the ground remembers between passes."""

    def __init__(self, run_dir: Path):
        self.path = Path(run_dir) / "ground-state.json"
        data = load_json(self.path, {})
        self.boot_count: int | None = data.get("boot_count")
        self.staged: dict[str, str] = data.get("staged", {})
        self.fetched: list[str] = data.get("fetched", [])
        # Name to size of the files that were not whole: looked at again only when they changed
        self.invalid: dict[str, int] = data.get("invalid", {})

    def store(self) -> None:
        store_json(
            self.path,
            {"boot_count": self.boot_count, "staged": self.staged, "fetched": self.fetched, "invalid": self.invalid},
        )


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find_pass(context: Context, name: str) -> dict:
    passes, _ = opsplan.load_passes(context.plan)
    for item in passes:
        if item["name"] == name:
            return item
    raise ContextError(f"{context.plan}: no pass {name}")


def link_stop(item: dict) -> dt.datetime:
    """When the link of a pass is lost: the radio stop if it is before the planned end."""
    return item["radio_end"] or item["end"]


def next_pass(passes: list[dict], done: set[str], now: dt.datetime) -> dict | None:
    """The first pass that has not been run and has not ended."""
    for item in passes:
        if item["name"] not in done and item["end"] > now:
            return item
    return None


def emulator(control: str, line: str) -> dict:
    """Send one command to the link emulator and return its reply; an error reply raises."""
    from fprime_link_emulator.cli import send_command

    reply = send_command(control, line)
    if not reply.get("ok"):
        raise ContextError(f"link emulator: {line}: {reply.get('error')}")
    return reply


def build_sequences(seq_dir: Path, sources: dict[str, str]) -> dict[str, Path]:
    """Write the sources as binaries of the sequence workspace, build it, and return every built .wasm by name."""
    for name, source in sources.items():
        (Path(seq_dir) / "src" / "bin" / f"{name}.rs").write_text(source, encoding="utf-8")
    result = subprocess.run(
        ["fprime-wasm", "build"], cwd=seq_dir, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise ContextError(f"fprime-wasm build failed:\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}")
    built = Path(seq_dir) / "target" / "wasm32v1-none" / "release"
    return {path.name: path for path in built.glob("*.wasm")}
