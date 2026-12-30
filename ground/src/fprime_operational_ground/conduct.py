"""The conductor of a run: start the ground, then run the test of each pass at its time until stopped.

    fprime-yamcs (configuration file) -> for each pass of the plan: pytest test/ops -> record -> soak report

The conductor itself is the one of fprime-link-emulator (`fprime_link_emulator.conduct`): it keeps time,
the record of the passes and the report. This module says what a run of this deployment is: the ground is
fprime-yamcs, the test of a pass is a pytest of test/ops, and the plan is kept `days` days ahead by the
emulator's generator, or block by block by its stress planner when the context names `stress` rules.
With `power_on` and `power_off` in the context the conductor also plays the power switch of a device that
is on only around its passes and activities. It never commands the flight software itself.
Stop it with SIGINT or SIGTERM: it ends after the test in progress and stops the fprime-yamcs it started.
"""

from __future__ import annotations

import datetime as dt
import shutil
import sys
from pathlib import Path

from fprime_link_emulator.conduct import conductor, stressplan

from . import archive, ops, opsplan

TESTS = {"morning": "test_morning.py"}
DEFAULT_TEST = "test_pass.py"
YAMCS_START_S = 180
# File in the run directory by which soak/stop.sh says that the stop to come is on purpose
STOP_REQUEST = conductor.STOP_REQUEST


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def keep_planned(context: ops.Context, now: dt.datetime) -> None:
    """Plan `days` days from today when the plan is missing or ends sooner. Days already planned do not change."""
    if not context.generate:
        return
    zone_name = context.timezone
    if context.plan.exists():
        passes, zone = opsplan.load_passes(context.plan)
        zone_name = zone.key
        wanted = now.astimezone(zone).date() + dt.timedelta(days=context.days - 1)
        if passes and passes[-1]["start"].astimezone(zone).date() >= wanted:
            return
    from zoneinfo import ZoneInfo

    today = now.astimezone(ZoneInfo(zone_name)).date()
    opsplan.extend_plan(context.plan, today, context.days, context.seed, context.timezone)


def prune_results(context: ops.Context, now: dt.datetime) -> None:
    """Delete the ground logs of passes that passed longer ago than keep_results_h: they are most of what
    the record of a run grows by. The log, JUnit report and observations of every pass stay, and so do the
    ground logs of a pass that is not on record as passed, or is on record with anything else too."""
    if context.keep_results_h is None:
        return
    records = ops.read_records(context.run_dir)
    passed = {record["pass"] for record in records} - {record["pass"] for record in archive.evidence(context, now)}
    before = now.timestamp() - context.keep_results_h * 3600
    for path in context.results.glob("*-gds"):
        if path.is_dir() and path.name[: -len("-gds")] in passed and path.stat().st_mtime < before:
            shutil.rmtree(path, ignore_errors=True)


def tidy(context: ops.Context, now: dt.datetime) -> None:
    """What the conductor clears away as it goes: old ground logs and old rows of the archive"""
    prune_results(context, now)
    archive.prune(context, now)


def lead_s(context: ops.Context, item: dict) -> int:
    return context.morning_lead_s if item["kind"] == "morning" else context.pass_lead_s


def pytest_command(context_path: Path, context: ops.Context, tests: Path, item: dict) -> list[str]:
    return [
        sys.executable,
        "-m",
        "pytest",
        str(tests / TESTS.get(item["kind"], DEFAULT_TEST)),
        # A morning step that fails stops the test: later steps would run on a wrong footing. A pass test
        # only listens, and every check of it is reported
        *(["-x"] if item["kind"] == "morning" else []),
        "-p",
        "no:cacheprovider",
        "--dictionary",
        str(context.dictionary),
        "--data-transport-selection",
        "yamcs",
        "--ops-context",
        str(context_path),
        "--ops-pass",
        item["name"],
        f"--junitxml={context.results / (item['name'] + '.xml')}",
        "--logs",
        str(context.results / (item["name"] + "-gds")),
        "--log-directly",
    ]


def kept_and_tidied(context: ops.Context, now: dt.datetime, keep) -> object:
    """Keep the plan, then clear away: what the conductor asks at each of its ticks"""
    changed = keep(context, now)
    tidy(context, now)
    return changed


def the_run(context_path: Path, tests: Path, config: Path | None) -> conductor.Run:
    """The run of a context, for the conductor of fprime-link-emulator. `config` starts fprime-yamcs with
    the run; without it, one already running is used."""
    context_path, tests = Path(context_path).resolve(), Path(tests).resolve()
    context = ops.Context.load(context_path)
    run = conductor.Run(
        run_dir=context.run_dir,
        plan=context.plan,
        test_command=lambda item: pytest_command(context_path, context, tests, item),
        test_cwd=tests,
        lead_s=lambda item: lead_s(context, item),
        junit=lambda item: context.results / f"{item['name']}.xml",
        observed=lambda item: context.results / f"{item['name']}.json",
        control=context.control,
        keep_planned=lambda now: kept_and_tidied(context, now, keep_planned),
        endless=context.generate or context.stress is not None,
        planning_kinds=frozenset({"morning"}),
        sample=context.sample,
        known_issues=context.known_warnings,
        trend_rules=context.trend_rules,
    )
    if context.test_timeout_s is not None:
        run.test_timeout_s = context.test_timeout_s
    if context.stress is not None:
        try:
            rules = stressplan.load_rules(context.stress)
        except stressplan.RulesError as error:
            raise ops.ContextError(str(error)) from None
        # radio-cut is done by the emulator from the plan; any other needs its command
        unknown = {choice.name for choice in rules.disturbances} - {"none", "radio-cut"} - set(context.disturbances or {})
        if unknown:
            raise ops.ContextError(f"{context.stress}: no command in disturbances of the context for {sorted(unknown)}")
        run.keep_planned = lambda now: kept_and_tidied(context, now, lambda _, now: stressplan.roll(context.plan, rules, now))
    if config is not None:
        config = Path(config).resolve()
        run.ground = conductor.Ground(
            command=("fprime-yamcs", "-c", str(config), "--skip-browser-open"),
            cwd=config.parent,
            ready_url=f"http://{context.yamcs}/api/instances/{context.instance}",
            ready_timeout_s=YAMCS_START_S,
            log="fprime-yamcs.log",
        )
        # fprime-yamcs keeps its archive beside its configuration file
        run.restart_ground = archive.Restarts(context, config.parent / "yamcs-data", utc_now())
    if context.wakes:
        run.awake, run.power_on, run.power_off = context.awake, context.power_on, context.power_off
    for name, entry in (context.disturbances or {}).items():
        run.disturbances[name] = conductor.Disturbance(name=name, **entry)
    return run


def run(context_path: Path, tests: Path, config: Path | None, once: bool = False) -> int:
    """Conduct until stopped. `once` ends when no pass is left in the plan (a compressed plan written by hand)."""
    try:
        return conductor.conduct(the_run(context_path, tests, config), once)
    except (conductor.ConductError, TypeError) as error:
        raise ops.ContextError(str(error)) from None
