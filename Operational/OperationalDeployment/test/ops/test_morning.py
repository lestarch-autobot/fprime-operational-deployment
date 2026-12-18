"""The morning pass: plan the coming days, patch both scheduler tables and stage the pass sequences.

Run by the conductor shortly before the morning pass (`fprime-operational-ground conduct`), with `-x`: a step
that fails stops the test, so nothing later runs on a wrong footing. See README.md.
"""

import datetime as dt

from conftest import note_boot_count, realtime, wait_until
from fprime_operational_ground import ops, opsplan, scan

# Seconds a sequence of some tens of commands may take, each answered within the flight software
SEQUENCE_TIMEOUT_S = 120
# Seconds after the scheduled opening before the ground opens the link itself
OPENING_GRACE_S = 30
CFDP_CHANNELS = (0, 1)

built = {}
plan = {}


def test_the_coming_days_are_planned(context, planned, observed):
    """The pass plan reaches `days` days ahead, and the link emulator follows it"""
    zone = opsplan.load_passes(context.plan)[1]
    today = planned["start"].astimezone(zone).date()
    if context.generate:
        document = opsplan.extend_plan(context.plan, today, context.days, context.seed, context.timezone)
        ops.emulator(context.control, f"schedule load {context.plan}")
        observed["planned_passes"] = len(document["passes"])
    passes, _ = opsplan.load_passes(context.plan)
    assert any(item["name"] == planned["name"] for item in passes), "the plan lost the pass under test"
    plan["today"] = today


def test_the_morning_sequences_are_built(context, planned, observed):
    """One sequence per table, from the copy of the tables on the ground, each ending with SAVE_TABLE"""
    _, writes, state, gone = opsplan.plan_morning(
        context.plan,
        context.tables,
        plan["today"],
        context.days,
        context.collect_times(),
        context.timing(),
        int(planned["start"].timestamp()) + context.start_delay_s,
        context.bursts,
        context.sequence_dir,
    )
    sources = {
        ops.MORNING[table]: source
        for table, source in opsplan.sources_by_table(writes, plan["today"].isoformat(), gone).items()
    }
    for source in sources.values():
        assert ".SAVE_TABLE();" in source  # flight rule
    wasm = ops.build_sequences(context.seq_dir, sources)
    plan.update(writes=writes, gone=gone, state=state, sequences=sorted(sources))
    built.update(wasm)
    observed["rows_written"] = len(writes)
    observed["rows_disabled"] = len(gone)
    missing = [name for name in [*ops.STAGED, *(f"{name}.wasm" for name in sources)] if name not in wasm]
    assert not missing, f"not built: {missing}"


def test_the_link_is_open(context, planned, flight, observed):
    """The row of the pass opens the link; on a first day, or after a lost table, the ground opens it"""
    wait_until(planned["start"] + dt.timedelta(seconds=context.start_delay_s))
    opened = flight.fresh("Operational.bootCounter.BootCount", OPENING_GRACE_S + flight.wait_s) is not None
    observed["opened_by"] = "flight" if opened else "ground"
    if not opened:
        # What pass_open.wasm does. Each is safe to repeat
        flight.command("Operational.comStub.SET_LINK", ["OPEN"])
        for channel in CFDP_CHANNELS:
            flight.command("FileHandlingCfdp.cfdpManager.SetChannelFlow", [channel, "NOT_FROZEN"])


def test_the_start_count_is_read(flight, state, observed):
    """A restart since the last pass is recorded; the morning pass goes on, the tables are patched again"""
    before, count = note_boot_count(flight, state, observed, 60)
    observed["restarted"] = before is not None and count != before


def test_the_pass_sequences_are_staged(context, flight, state, observed):
    """The sequences the rows run are on board, sent by CFDP class 2 when they are new or changed"""
    sent = []
    for name in ops.STAGED:
        data = built[name].read_bytes()
        if state.staged.get(name) == ops.digest(data):
            continue
        flight.uplink(data, name)
        state.staged[name] = ops.digest(data)
        state.store()
        sent.append(name)
    observed["staged"] = sent


def test_the_tables_are_patched(context, flight, observed):
    """Each morning sequence is sent, run by command and saves its table; then the ground keeps its copy"""
    for table, name in ops.MORNING.items():
        if name not in plan["sequences"]:
            continue
        flight.uplink(built[f"{name}.wasm"].read_bytes(), f"{name}.wasm")
        start = flight.mark()
        flight.run_sequence("wasmSeq1", f"{context.sequence_dir}{name}.wasm", SEQUENCE_TIMEOUT_S)
        saved = f"Operational.{opsplan.TABLES[table]['scheduler']}.TableSaved"
        assert flight.seen(saved, start, flight.wait_s) is not None, f"{name}: no {saved}"
    opsplan.store_state(context.tables, plan["state"])
    observed["tables_patched"] = plan["sequences"]


def test_no_fatal_or_unknown_warning(flight, allowed, observed):
    """Realtime events of the morning pass. No stored data comes down in it"""
    seen = realtime(flight)
    observed["events"] = scan.summary(seen)
    failing = scan.failures(seen, allowed)
    assert not failing, f"{len(failing)} failing events, first: {failing[0]}"
