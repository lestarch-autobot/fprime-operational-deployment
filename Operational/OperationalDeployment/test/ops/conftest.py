"""Fixtures of the operations tests: the context of the run, the pass under test and the flight software."""

import datetime as dt
import time

import pytest
from fprime_operational_ground import ops, retry, scan
from fprime_operational_ground.flight import Flight
from fprime_operational_ground.session import Session


def pytest_addoption(parser):
    parser.addoption("--ops-context", required=True, help="context file of the run (ops.Context)")
    parser.addoption("--ops-pass", required=True, help="name of the pass under test, as in the pass plan")


@pytest.fixture(scope="session")
def context(request):
    return ops.Context.load(request.config.getoption("--ops-context"))


@pytest.fixture(scope="session")
def planned(context, request):
    """The pass under test, from the pass plan."""
    return ops.find_pass(context, request.config.getoption("--ops-pass"))


@pytest.fixture(scope="session")
def state(context):
    return ops.GroundState(context.run_dir)


@pytest.fixture(scope="session")
def flight(fprime_test_api_session, context):
    session = Session(context.yamcs, context.instance)
    return Flight(fprime_test_api_session, session, retry.round_trip_s(context.link_config))


@pytest.fixture(scope="session")
def observed(context, planned):
    """What the test saw, written to results/<pass>.json whatever the verdict."""
    data = {"pass": planned["name"], "kind": planned["kind"]}
    yield data
    ops.store_json(context.results / f"{planned['name']}.json", data)


@pytest.fixture(scope="session")
def allowed(context, severities):
    entries = scan.load_allowed(context.known_warnings)
    scan.check_allowed(entries, severities)
    return entries


@pytest.fixture(scope="session")
def severities(context):
    return scan.severities(context.dictionary)


def wait_until(when: dt.datetime) -> None:
    """Sleep until the time; a time that has passed returns at once."""
    delay = (when - dt.datetime.now(dt.timezone.utc)).total_seconds()
    if delay > 0:
        time.sleep(delay)


def realtime(flight, start: int = 0) -> list:
    return [scan.Seen(name, severity, seconds, "realtime") for name, severity, seconds in flight.realtime_events(start)]


def note_boot_count(flight, state, observed, timeout_s: float):
    """Read the start count in realtime telemetry and compare it with the one of the pass before."""
    count = flight.fresh("Operational.bootCounter.BootCount", timeout_s)
    assert count is not None, f"no BootCount in realtime telemetry in {timeout_s:.0f} s"
    before = state.boot_count
    observed["boot_count"] = count
    observed["boot_count_before"] = before
    state.boot_count = count
    state.store()
    return before, count
