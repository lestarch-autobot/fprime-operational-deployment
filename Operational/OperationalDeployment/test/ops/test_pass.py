"""A data pass: the flight software opens the link, sends its catalog by CFDP class 2 and closes the link.

The ground listens. It sends nothing, so nothing is resent. Run by the conductor shortly before the pass. See
README.md.
"""

import datetime as dt
import json
import urllib.request
from pathlib import Path

import pytest
from conftest import note_boot_count, realtime, wait_until
from fprime_link_emulator.conduct import report
from fprime_operational_ground import ops, products, scan

# Seconds after the scheduled opening within which realtime telemetry must arrive
OPENING_GRACE_S = 60
# Seconds after the link is lost for YAMCS to store what arrived
SETTLE_S = 10
# The catalog reports the file it could not send with this event, and sends no more in the pass
HALT_EVENT = "DataProducts.dpCat.DpFileXmitError"


def transfers(context) -> dict:
    """Count of the downlink transfers YAMCS knows, by state. Evidence only: the files are the check."""
    address = f"http://{context.yamcs}/api/filetransfer/{context.instance}/CfdpService/transfers"
    try:
        with urllib.request.urlopen(address, timeout=10) as reply:
            listed = json.load(reply).get("transfers", [])
    except (OSError, ValueError) as error:
        return {"error": str(error)}
    counts = {}
    for item in listed:
        if item.get("direction") == "DOWNLOAD":
            counts[item.get("state")] = counts.get(item.get("state"), 0) + 1
    return counts


@pytest.fixture(scope="module")
def listened(context, planned, flight, state, severities, observed):
    """Follow the pass from its opening to the loss of the link, then take what came down."""
    result = {"recorded": [], "invalid": [], "files": []}
    wait_until(planned["start"] + dt.timedelta(seconds=context.start_delay_s))
    result["opened"] = (
        flight.fresh("Operational.bootCounter.BootCount", OPENING_GRACE_S + flight.wait_s) is not None
    )
    if result["opened"]:
        result["boot"] = note_boot_count(flight, state, observed, 60)
        observed["wakes"] = context.wakes
    wait_until(ops.link_stop(planned) + dt.timedelta(seconds=SETTLE_S))
    event_container = next(
        item["id"]
        for item in json.loads(Path(context.dictionary).read_text(encoding="utf-8"))["containers"]
        if item["name"] == "Operational.eventLoggerDp.ComBuffContainer"
    )
    context.products.mkdir(parents=True, exist_ok=True)
    result["containers"] = 0
    try:
        for item in flight.session.downlinked():
            if item.name in state.fetched:
                continue
            packet = flight.session.fetch(item.name)
            if state.invalid.get(item.name) == len(packet):
                continue  # failed the pass that first saw it; taken again only when it has changed
            path = context.products / Path(item.name).name.lstrip("._")
            path.write_bytes(packet)
            try:
                product = products.parse(packet)
                events = scan.recorded(path, severities) if product.container_id == event_container else None
            except (products.ProductError, scan.ScanError) as error:
                # Not marked as fetched: a file that is whole in a later pass is taken then
                state.invalid[item.name] = len(packet)
                result["invalid"].append(f"{path.name}: {error}")
                continue
            state.invalid.pop(item.name, None)
            state.fetched.append(item.name)
            # The copy in the run directory is the record: a full bucket refuses every later file
            flight.session.discard(item.name)
            result["files"].append(path.name)
            if events is not None:
                result["containers"] += 1
                result["recorded"] += events
    finally:
        state.store()
    result["realtime"] = realtime(flight)
    observed.update(
        opened=result["opened"],
        files=len(result["files"]),
        invalid=result["invalid"],
        transfers=transfers(context),
        events=scan.summary([*result["realtime"], *result["recorded"]]),
        recorded_events=len(result["recorded"]),
        event_containers=result["containers"],
    )
    return result


def test_the_link_opened(listened):
    """The row of the pass ran pass_start.wasm: realtime telemetry arrived"""
    assert listened["opened"], "no realtime telemetry after the scheduled opening: the pass did not open"


def test_no_restart(context, listened):
    """The start count is the one of the pass before; a device switched on for the pass has a later one.
    A disturbance of the plan that restarts the flight software allows one start more, once"""
    assert listened["opened"], "the pass did not open"
    before, count = listened["boot"]
    if context.wakes:
        assert before is None or count > before, f"BootCount {count} is not above {before}: the device did not sleep"
        return
    meant = report.restarts_pending(ops.read_records(context.run_dir))
    assert before is None or 0 <= count - before <= meant, (
        f"BootCount went from {before} to {count} since the last pass, with {meant} restarts meant"
    )


def halted(listened) -> str:
    """Said of a pass that brought nothing when the catalog reported a failed transfer in it: the catalog
    then sends no more in the pass. known-warnings.yml lets exactly this text through, by its issue"""
    seen = any(event.name == HALT_EVENT for event in listened["realtime"])
    return ": the catalog halted on a failed transfer" if seen else ""


def test_files_arrived_correct(listened):
    """At least one data product came down, and every file that came down is whole: both hashes pass"""
    assert not listened["invalid"], f"files that are not whole data products: {listened['invalid']}"
    assert listened["files"], f"no data product came down in the pass{halted(listened)}"


def test_no_fatal_or_unknown_warning_in_realtime(listened, allowed):
    failing = scan.failures(listened["realtime"], allowed)
    assert not failing, f"{len(failing)} failing realtime events, first: {failing[0]}"


def test_no_fatal_or_unknown_warning_in_the_record(listened, allowed):
    """The recorded events that came down: they cover the time the link was closed. A pass without a
    container of recorded events has scanned nothing, and fails"""
    assert listened["containers"], (
        f"no container of recorded events came down{halted(listened)}: the closed time was not scanned"
    )
    failing = scan.failures(listened["recorded"], allowed)
    assert not failing, f"{len(failing)} failing recorded events, first: {failing[0]}"
