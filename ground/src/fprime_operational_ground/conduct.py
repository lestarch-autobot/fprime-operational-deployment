"""The conductor of a run: start the ground, then run the test of each pass at its time until stopped.

    fprime-yamcs (configuration file) -> for each pass of the plan: pytest test/ops -> record -> soak report

The work of a pass is an integration test (test/ops); the conductor only keeps time. It keeps the pass plan
`days` days ahead, so a morning pass is always planned, and it never commands the flight software itself.
With `power_on` and `power_off` in the context it also plays the power switch of a device that is on only
around its passes and activities: it runs the one command shortly before each and the other shortly after.
Stop it with SIGINT or SIGTERM: it ends after the test in progress and stops the fprime-yamcs it started.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import ops, opsplan, report

TESTS = {"morning": "test_morning.py"}
DEFAULT_TEST = "test_pass.py"
YAMCS_START_S = 180
EMULATOR_START_S = 60


class Stop(Exception):
    """The operator asked the run to end."""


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


def run_test(context_path: Path, context: ops.Context, tests: Path, item: dict, stop: list) -> dict:
    """Run the test of one pass and return its record. A stop of the conductor ends the test: its record
    says `stopped`, which is not a failure of the flight software."""
    context.results.mkdir(parents=True, exist_ok=True)
    started = utc_now()
    observed = context.results / f"{item['name']}.json"
    observed.unlink(missing_ok=True)  # of an earlier attempt at this pass
    stopped = False
    with (context.results / f"{item['name']}.log").open("w", encoding="utf-8") as log:
        with subprocess.Popen(
            pytest_command(context_path, context, tests, item),
            cwd=tests,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        ) as process:
            while process.poll() is None:
                if stop and not stopped:
                    stopped = True
                    os.killpg(process.pid, signal.SIGINT)
                try:
                    process.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    pass
            code = process.returncode
    return {
        "pass": item["name"],
        "kind": item["kind"],
        "start": item["start"].isoformat(),
        "end": item["end"].isoformat(),
        "loop": item["loop"],
        "ran": started.isoformat(),
        "finished": utc_now().isoformat(),
        "verdict": "stopped" if stopped else "pass" if code == 0 else "fail",
        "exit_code": code,
        "observed": ops.load_json(observed, None),
    }


def missed(item: dict, now: dt.datetime) -> dict:
    return {
        "pass": item["name"],
        "kind": item["kind"],
        "start": item["start"].isoformat(),
        "end": item["end"].isoformat(),
        "loop": item["loop"],
        "ran": None,
        "finished": now.isoformat(),
        "verdict": "missed",
        "exit_code": None,
        "observed": None,
    }


def start_yamcs(config: Path, context: ops.Context) -> subprocess.Popen:
    """Start fprime-yamcs from its configuration file alone, and wait for YAMCS to answer.

    A YAMCS that already answers at the address is someone else's: it is not used, and nothing is started."""
    context.run_dir.mkdir(parents=True, exist_ok=True)
    address = f"http://{context.yamcs}/api/instances/{context.instance}"
    try:
        with urllib.request.urlopen(f"http://{context.yamcs}/api", timeout=5):
            pass
    except urllib.error.HTTPError:
        answers = True
    except OSError:
        answers = False
    else:
        answers = True
    if answers:
        raise ops.ContextError(f"a YAMCS already answers at {context.yamcs}; it is not this conductor's")
    log = (context.run_dir / "fprime-yamcs.log").open("a", encoding="utf-8")
    process = subprocess.Popen(  # pylint: disable=consider-using-with
        ["fprime-yamcs", "-c", str(config)],
        cwd=config.parent,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    deadline = time.monotonic() + YAMCS_START_S
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise ops.ContextError(f"fprime-yamcs ended with {process.returncode}; see {log.name}")
        try:
            with urllib.request.urlopen(address, timeout=5):
                pass
        except OSError:
            time.sleep(2)
            continue
        time.sleep(2)
        if process.poll() is None:  # the one that answers is the one started here
            return process
    stop_yamcs(process)
    raise ops.ContextError(f"YAMCS did not answer at {context.yamcs} in {YAMCS_START_S} s")


def stop_yamcs(process: subprocess.Popen) -> None:
    """Stop the process group this conductor started, and nothing else."""
    if process.poll() is not None:
        return
    os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=30)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def load_plan(context: ops.Context) -> None:
    """Give the pass plan to the link emulator, which fprime-yamcs starts after YAMCS answers."""
    deadline = time.monotonic() + EMULATOR_START_S
    while True:
        try:
            ops.emulator(context.control, f"schedule load {context.plan}")
            return
        except OSError as error:
            if time.monotonic() >= deadline:
                raise ops.ContextError(f"link emulator at {context.control}: {error}") from None
            time.sleep(2)


POWER_LOG = "power.jsonl"
POWER_RETRY_S = 20


def wanted_on(context: ops.Context, now: dt.datetime) -> bool:
    return any(start <= now < end for start, end in context.awake())


def switch(context: ops.Context, on: bool, now: dt.datetime) -> bool:
    """Run the power command and record it; True when it succeeded."""
    command = context.power_on if on else context.power_off
    try:
        result = subprocess.run(list(command), capture_output=True, text=True, timeout=60, check=False)
        code, said = result.returncode, (result.stdout + result.stderr).strip()[-300:]
    except (OSError, subprocess.TimeoutExpired) as error:
        code, said = -1, str(error)
    line = {"time": now.isoformat(), "power": "on" if on else "off", "exit_code": code, "output": said}
    with (context.run_dir / POWER_LOG).open("a", encoding="utf-8") as log:
        log.write(json.dumps(line) + "\n")
    print(f"{now:%Y-%m-%dT%H:%M:%SZ} power {line['power']}: {'done' if code == 0 else f'failed ({said})'}", flush=True)
    return code == 0


def keep_power(context: ops.Context, stop: list) -> None:
    """Until stopped: the flight software is on inside the wake windows of the plan and off outside them.
    The plan is read again each time, so a plan that grows is followed. A command that fails is tried again."""
    state = None  # not known at the start: the first command sets it
    retry_at = 0.0
    while not stop:
        try:
            on = wanted_on(context, utc_now())
        except (opsplan.PlanError, OSError) as error:  # a plan half written: read again
            print(f"power: {error}", flush=True)
            on = state
        if on is not None and on != state and time.monotonic() >= retry_at:
            if switch(context, on, utc_now()):
                state = on
            else:
                retry_at = time.monotonic() + POWER_RETRY_S
        time.sleep(1.0)


# File in the run directory by which soak/stop.sh says that the stop to come is on purpose
STOP_REQUEST = "stop-requested"


def sleep_until(when: dt.datetime, stop: list) -> None:
    while not stop:
        remaining = (when - utc_now()).total_seconds()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 1.0))
    raise Stop()


def run(context_path: Path, tests: Path, config: Path | None, once: bool = False) -> int:
    """Conduct until stopped. `config` starts fprime-yamcs here; without it, one already running is used.
    `once` ends when no pass is left in the plan (a compressed plan written by hand)."""
    context_path, tests = Path(context_path).resolve(), Path(tests).resolve()
    context = ops.Context.load(context_path)
    stop: list = []
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, lambda *_: stop.append(True))
    # No pass from before the conductor first started is its to run or to miss
    born = ops.load_json(context.run_dir / "conductor.json", None) or {"first_start": utc_now().isoformat()}
    born.pop("stopped", None)
    (context.run_dir / STOP_REQUEST).unlink(missing_ok=True)
    born["plan"] = str(context.plan)  # the report compares it with the record
    ops.store_json(context.run_dir / "conductor.json", born)
    first_start = dt.datetime.fromisoformat(born["first_start"])
    keep_planned(context, utc_now())
    yamcs = start_yamcs(Path(config).resolve(), context) if config is not None else None
    if context.wakes:
        # A daemon: it ends with the conductor, and leaves the flight software as it is
        threading.Thread(target=keep_power, args=(context, stop), daemon=True).start()
    try:
        load_plan(context)
        while not stop:
            now = utc_now()
            keep_planned(context, now)
            passes, _ = opsplan.load_passes(context.plan)
            records = ops.read_records(context.run_dir)
            # A test ended by a stop of the conductor has not run its pass: it is run again while the pass
            # lasts, and the pass is missed after that
            done = {record["pass"] for record in records if record["verdict"] != "stopped"}
            patched = any(record["kind"] == "morning" and record["verdict"] in ("pass", "fail") for record in records)
            for item in passes:  # a pass that ended while the conductor was down or busy is on record as missed
                if item["name"] in done or item["end"] > now:
                    continue
                if item["end"] > first_start:
                    ops.append_record(context.run_dir, missed(item, now))
                done.add(item["name"])
            item = ops.next_pass(passes, done, now)
            if item is None:
                if once or not context.generate:
                    break
                sleep_until(now + dt.timedelta(minutes=10), stop)
                continue
            print(f"{now:%Y-%m-%dT%H:%M:%SZ} next: {item['name']} at {item['start'].isoformat()}", flush=True)
            sleep_until(item["start"] - dt.timedelta(seconds=lead_s(context, item)), stop)
            if item["kind"] != "morning" and not patched:
                # No morning test has run in this run: no row on board opens this pass, and nothing is judged
                record = {**missed(item, utc_now()), "verdict": "waiting"}
            else:
                record = run_test(context_path, context, tests, item, stop)
            ops.append_record(context.run_dir, record)
            print(f"{utc_now():%Y-%m-%dT%H:%M:%SZ} {item['name']}: {record['verdict']}", flush=True)
            report.write(context.run_dir, plan=context.plan)
    except Stop:
        pass
    finally:
        # Stopped on purpose (soak/stop.sh leaves the request): the report says so, and does not take the
        # silence for a failure. A bare signal, such as the end of a login session, is not a purpose.
        if stop and (context.run_dir / STOP_REQUEST).exists():
            ops.store_json(context.run_dir / "conductor.json", {**born, "stopped": utc_now().isoformat()})
        report.write(context.run_dir, plan=context.plan)
        if yamcs is not None:
            stop_yamcs(yamcs)
    return 0
