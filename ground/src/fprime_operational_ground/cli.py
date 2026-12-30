"""fprime-operational-ground: command line of the ground tooling."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

from fprime_link_emulator.conduct import known, report

from . import __version__, conduct, launch, ops, opsplan, products


def _session(args):
    # yamcs-client is only needed by the commands that talk to YAMCS
    from .session import Session

    return Session(args.yamcs, args.instance)


def _print_events(session, count: int) -> None:
    for event in session.events(count):
        print(
            event.generation_time.strftime("%H:%M:%S"),
            event.severity,
            event.source,
            event.event_type,
            "|",
            event.message,
        )


def _up(args) -> int:
    return launch.run(
        args.dictionary,
        args.link_config,
        args.flight,
        args.bridge_port,
        args.link_control,
        args.logs,
        args.yamcs_arguments,
    )


def _cmd(args) -> int:
    session = _session(args)
    arguments = {}
    for pair in args.arguments:
        key, separator, value = pair.partition("=")
        if not separator:
            raise SystemExit(f"argument {pair!r}: expected name=value")
        arguments[key] = session_argument(value)
    command = session.command(args.name, **arguments)
    print("sent", command.name, command.id)
    time.sleep(args.wait)
    _print_events(session, 8)
    return 0


def session_argument(text: str):
    from .session import parse_argument

    return parse_argument(text)


def _events(args) -> int:
    _print_events(_session(args), args.count)
    return 0


def _tlm(args) -> int:
    for name, value in _session(args).telemetry(*args.substrings):
        print(name, "=", value)
    return 0


def _uplink(args) -> int:
    session = _session(args)
    state = session.uplink(
        args.file.read_bytes(),
        args.destination,
        reliable=args.reliable,
        timeout=args.timeout,
    )
    print(args.destination, "->", state)
    if not args.reliable:
        print("class 1 is unacknowledged: check the events for RxDestPathRejected")
    _print_events(session, 5)
    return 0 if state == "COMPLETED" else 1


def _dp_list(args) -> int:
    for item in _session(args).downlinked(args.substring):
        print(item.name, item.size)
    return 0


def _dp_fetch(args) -> int:
    session = _session(args)
    args.output.mkdir(parents=True, exist_ok=True)
    names = args.names or [item.name for item in session.downlinked(args.substring)]
    failed = 0
    written = set()
    for name in names:
        packet = session.fetch(name, timeout=args.timeout)
        # YAMCS names "./DpCat/Dp_1.fdp" as "._DpCat_Dp_1.fdp": drop the leading dot, which hides the file
        path = args.output / Path(name).name.lstrip("._")
        if path == args.output or path in written:
            print(
                f"{name}: no usable or a repeated file name, not written",
                file=sys.stderr,
            )
            failed += 1
            continue
        written.add(path)
        path.write_bytes(packet)
        failed += _check(path, packet, args.dictionary, args.jpeg)
    return 1 if failed else 0


def _check(path: Path, packet: bytes, dictionary: Path | None, jpeg: bool) -> int:
    try:
        product = products.parse(packet)
    except products.ProductError as error:
        print(f"{path}: INVALID: {error}")
        return 1
    print(
        f"{path}: container {product.container_id:#x} time {product.seconds}.{product.microseconds:06d} "
        f"{len(product.data)} data bytes{' (compressed)' if product.compressed else ''}, hashes pass"
    )
    if jpeg:
        try:
            image, info = products.extract_jpeg(packet)
        except products.ProductError as error:
            print(f"{path}: no JPEG: {error}")
            return 1
        path.with_suffix(".jpg").write_bytes(image)
        print(f"{path.with_suffix('.jpg')}: {json.dumps(info)}")
    elif dictionary is not None:
        print(f"{products.decode(path, dictionary)}: decoded")
    return 0


def _dp_check(args) -> int:
    failed = sum(
        _check(path, path.read_bytes(), args.dictionary, args.jpeg)
        for path in args.files
    )
    return 1 if failed else 0


def _clock(text: str) -> dt.time:
    try:
        return dt.datetime.strptime(text, "%H:%M").time()
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r}: expected HH:MM") from None


def _plan_morning(args) -> int:
    try:
        timing = opsplan.Timing(
            start_delay_s=args.start_delay,
            end_lead_s=args.end_lead,
            not_before_s=args.not_before,
            burst_delay_s=args.burst_delay,
        )
        now = None
        if args.run_at is not None:
            run_at = dt.datetime.fromisoformat(args.run_at)
            if run_at.tzinfo is None:
                raise opsplan.PlanError("--run-at needs a UTC offset, such as 2026-12-16T07:45:00-08:00")
            now = int(run_at.timestamp())
        source, writes, state, gone = opsplan.plan_morning(
            args.plan, args.state, dt.date.fromisoformat(args.day), args.days, args.collect_at, timing, now, args.bursts
        )
        _, zone = opsplan.load_passes(args.plan)
    except (opsplan.PlanError, ValueError, OSError) as error:
        print(f"plan-morning: {error}", file=sys.stderr)
        return 1
    args.output.write_text(source, encoding="utf-8")
    opsplan.store_state(args.state, state)
    print(opsplan.listing(writes, zone))
    for index, item in gone:
        print(f"disabled: {item.table} row {index}, {item.name} is no longer planned")
    print(f"{len(writes)} rows -> {args.output}; tables recorded in {args.state}")
    return 0


def _plan_wake(args) -> int:
    from . import wakeplan

    try:
        plan, activities = wakeplan.generate(
            dt.datetime.fromisoformat(args.epoch), args.days, args.seed, args.timezone, round(args.day_hours * 3600)
        )
    except (ValueError, KeyError) as error:
        print(f"plan-wake: {error}", file=sys.stderr)
        return 1
    args.plan.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    args.activities.write_text(json.dumps(activities, indent=2) + "\n", encoding="utf-8")
    opsplan.load_passes(args.plan)
    opsplan.load_activities(args.activities)
    print(f"{len(plan['passes'])} passes -> {args.plan}; {len(activities)} activities -> {args.activities}")
    return 0


def _conduct(args) -> int:
    try:
        return conduct.run(args.context, args.tests, args.config, args.once)
    except (ops.ContextError, opsplan.PlanError, OSError) as error:
        print(f"conduct: {error}", file=sys.stderr)
        return 1


def _soak_report(args) -> int:
    try:
        context = ops.Context.load(args.context)
    except ops.ContextError as error:
        print(f"soak-report: {error}", file=sys.stderr)
        return 2
    stale = None if args.stale_hours is None else args.stale_hours * 3600
    try:
        summary = report.write(
            context.run_dir,
            stale,
            context.plan,
            window=args.window,
            known=context.known_warnings,
            rules=context.trend_rules,
            title="Operational deployment soak",
        )
    except (known.KnownError, OSError, ValueError) as error:
        print(f"soak-report: {error}", file=sys.stderr)
        return 2
    name = "window-summary.md" if args.window else "summary.md"
    print((context.run_dir / name).read_text(encoding="utf-8"))
    return 0 if summary["verdict"] == "pass" else 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fprime-operational-ground", description=__doc__
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--yamcs", default="localhost:8090", help="YAMCS HTTP address (%(default)s)"
    )
    parser.add_argument(
        "--instance", default="fprime-project", help="YAMCS instance (%(default)s)"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    up = commands.add_parser(
        "up", help="run fprime-yamcs and the link emulator until interrupted"
    )
    up.add_argument("--dictionary", type=Path, required=True)
    up.add_argument(
        "--flight",
        default="listen:127.0.0.1:50001",
        metavar="MODE:HOST:PORT",
        help="endpoint of the link emulator the flight software uses (%(default)s)",
    )
    up.add_argument(
        "--bridge-port",
        type=int,
        default=50000,
        help="loopback TCP port of fprime-comm-bridge (%(default)s)",
    )
    up.add_argument("--link-config", type=Path, help="link emulator configuration file")
    up.add_argument(
        "--link-control",
        default="127.0.0.1:50100",
        help="link emulator control channel (%(default)s)",
    )
    up.add_argument("--logs", type=Path, default=Path("logs"))
    up.add_argument(
        "yamcs_arguments",
        nargs=argparse.REMAINDER,
        help="after --: further fprime-yamcs arguments, e.g. --yamcs-data-dir",
    )
    up.set_defaults(function=_up)

    cmd = commands.add_parser(
        "cmd", help="send a command, then print the latest events"
    )
    cmd.add_argument("name", help="e.g. CdhCore.cmdDisp.CMD_NO_OP")
    cmd.add_argument("arguments", nargs="*", metavar="name=value")
    cmd.add_argument(
        "--wait",
        type=float,
        default=3.0,
        help="seconds before the events are read (%(default)s)",
    )
    cmd.set_defaults(function=_cmd)

    events = commands.add_parser("events", help="print the latest events")
    events.add_argument("count", nargs="?", type=int, default=15)
    events.set_defaults(function=_events)

    tlm = commands.add_parser(
        "tlm", help="print the channels whose name holds a substring"
    )
    tlm.add_argument("substrings", nargs="+")
    tlm.set_defaults(function=_tlm)

    uplink = commands.add_parser("uplink", help="uplink a file by CFDP")
    uplink.add_argument("file", type=Path)
    uplink.add_argument(
        "destination", help="path on board, relative to the CFDP receive directory"
    )
    uplink.add_argument(
        "--reliable", action="store_true", help="CFDP class 2 instead of class 1"
    )
    uplink.add_argument(
        "--timeout",
        type=float,
        help="seconds to wait for the transfer to end (default: 120 and 1 for each 200 bytes)",
    )
    uplink.set_defaults(function=_uplink)

    dp_list = commands.add_parser("dp-list", help="list the downlinked files")
    dp_list.add_argument("substring", nargs="?", default="")
    dp_list.set_defaults(function=_dp_list)

    dp_fetch = commands.add_parser(
        "dp-fetch", help="download downlinked data products and check them"
    )
    dp_fetch.add_argument(
        "names", nargs="*", help="object names (default: all that match --substring)"
    )
    dp_fetch.add_argument("--substring", default=".fdp")
    dp_fetch.add_argument("--output", type=Path, default=Path("products"))
    dp_fetch.add_argument(
        "--timeout", type=float, default=0.0, help="seconds to wait for a named object"
    )
    dp_fetch.add_argument(
        "--dictionary", type=Path, help="decode to JSON with fprime-dp"
    )
    dp_fetch.add_argument(
        "--jpeg", action="store_true", help="camera products: write the JPEG"
    )
    dp_fetch.set_defaults(function=_dp_fetch)

    morning = commands.add_parser(
        "plan-morning",
        help="write the morning sequence that schedules the passes and collection runs of the coming days",
    )
    morning.add_argument("--plan", type=Path, required=True, help="pass plan of fprime-link-emulator-plan")
    morning.add_argument("--state", type=Path, default=Path("ops-tables.json"), help="ground copy of both tables")
    morning.add_argument("--day", required=True, help="day of the morning pass, YYYY-MM-DD in the plan's time zone")
    morning.add_argument("--days", type=int, default=3, help="days to schedule, from --day (default 3)")
    morning.add_argument(
        "--collect-at", type=_clock, action="append", default=None, help="local time of a collection run, HH:MM"
    )
    morning.add_argument("--start-delay", type=int, default=5, help="seconds from pass start to the opening")
    morning.add_argument("--end-lead", type=int, default=15, help="seconds from the end sequence to pass end")
    morning.add_argument(
        "--not-before", type=int, default=120, help="seconds after the run within which no row is written"
    )
    morning.add_argument(
        "--bursts",
        action="store_true",
        help="each day, run burst.wasm in the evening pass and midway between the morning pass and the next",
    )
    morning.add_argument("--burst-delay", type=int, default=120, help="seconds from pass start to its burst")
    morning.add_argument("--run-at", help="when the sequence will run, ISO 8601 with offset (default: morning pass)")
    morning.add_argument("-o", "--output", type=Path, required=True, help="Rust source to write, seq/src/bin/morning.rs")
    morning.set_defaults(function=_plan_morning)

    dp_check = commands.add_parser("dp-check", help="check local data product files")
    dp_check.add_argument("files", nargs="+", type=Path)
    dp_check.add_argument(
        "--dictionary", type=Path, help="decode to JSON with fprime-dp"
    )
    dp_check.add_argument(
        "--jpeg", action="store_true", help="camera products: write the JPEG"
    )
    dp_check.set_defaults(function=_dp_check)

    run = commands.add_parser(
        "conduct",
        help="run the test of each pass of the plan at its time, until stopped (SIGINT)",
        description="Keeps the pass plan days ahead and runs test/ops/test_morning.py or test_pass.py for each "
        "pass. Writes passes.jsonl, results/ and the soak report into the run directory of the context.",
    )
    run.add_argument("context", type=Path, help="context file of the run (JSON; see test/ops/README.md)")
    run.add_argument("--tests", type=Path, default=Path("test/ops"), help="directory of the operations tests")
    run.add_argument(
        "--config", type=Path, help="start fprime-yamcs from this configuration file (fprime-gds.yml) and stop it at the end"
    )
    run.add_argument("--once", action="store_true", help="end when the plan has no pass left")
    run.set_defaults(function=_conduct)

    wake = commands.add_parser(
        "plan-wake",
        help="write the plan of a device that is on only around its activities, in short days",
        description="Each day: a morning pass, a photo activity outside the passes, a pass with a photo activity, "
        "and an evening pass 4 h after the morning pass. Writes a pass plan and the file of the activities.",
    )
    wake.add_argument("--epoch", required=True, help="start of the first day, ISO 8601 with offset")
    wake.add_argument("--days", type=int, required=True)
    wake.add_argument("--day-hours", type=float, default=6.0, help="length of a day (default 6)")
    wake.add_argument("--seed", type=int, default=0)
    wake.add_argument("--timezone", default="UTC")
    wake.add_argument("--plan", type=Path, required=True, help="pass plan to write")
    wake.add_argument("--activities", type=Path, required=True, help="activities file to write")
    wake.set_defaults(function=_plan_wake)

    soak = commands.add_parser(
        "soak-report", help="write and print the soak report of a conducted run; exit 1 when the run fails"
    )
    soak.add_argument("context", type=Path)
    soak.add_argument(
        "--stale-hours", type=float, help="fail when the newest pass record is older: the conductor is silent"
    )
    soak.add_argument(
        "--window",
        action="store_true",
        help="judge only the passes recorded since the report with --window before: a failure fails one report",
    )
    soak.set_defaults(function=_soak_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "up" and args.yamcs_arguments[:1] == ["--"]:
        args.yamcs_arguments = args.yamcs_arguments[1:]
    return args.function(args)


if __name__ == "__main__":
    sys.exit(main())
