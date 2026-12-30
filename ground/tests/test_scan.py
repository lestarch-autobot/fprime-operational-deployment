from pathlib import Path
import struct
import zlib

import pytest
from fprime_operational_ground import products, scan

TABLE = {
    1: ("A.b.Fine", "ACTIVITY_HI"),
    2: ("ComCcsds.comQueue.QueueOverflow", "WARNING_HI"),
    3: ("A.b.Bad", "WARNING_HI"),
    4: ("A.b.Dead", "FATAL"),
}
ISSUE = "https://github.com/lestarch-autobot/fprime-operational-deployment/issues/12"


def event(identifier, seconds=100, descriptor=scan.PACKET_DESCRIPTOR_LOG, extra=b"\x01\x02"):
    body = scan.EVENT.pack(scan.SENTRY, descriptor, identifier, 2, 0, seconds, 500000) + extra
    return scan.RECORD.pack(0x10006000, len(body)) + body


def container(data: bytes) -> bytes:
    header = products.HEADER.pack(products.PACKET_DESCRIPTOR_DP, 0x10006000, 0, 2, 0, 1, 0, 0, bytes(32), 0, len(data))
    return (
        header + products.HASH.pack(zlib.crc32(header)) + data + products.HASH.pack(zlib.crc32(data))
    )


def write(tmp_path, data):
    path = tmp_path / "events.fdp"
    path.write_bytes(container(data))
    return path


def test_recorded_events_are_read_in_order(tmp_path):
    seen = scan.recorded(write(tmp_path, event(1) + event(3, 101) + event(4, 102)), TABLE)
    assert [(item.name, item.severity) for item in seen] == [
        ("A.b.Fine", "ACTIVITY_HI"),
        ("A.b.Bad", "WARNING_HI"),
        ("A.b.Dead", "FATAL"),
    ]
    assert seen[1].seconds == 101.5 and seen[1].source == "events.fdp"


def test_an_event_the_dictionary_does_not_know_fails(tmp_path):
    seen = scan.recorded(write(tmp_path, event(99)), TABLE)
    assert scan.failures(seen, {}) == seen


@pytest.mark.parametrize(
    "data",
    [event(1)[:-1], event(1) + b"\x00\x00", event(1, descriptor=4), struct.pack(">IQ", 1, 3) + b"abc"],
)
def test_a_damaged_record_is_refused(tmp_path, data):
    with pytest.raises(scan.ScanError):
        scan.recorded(write(tmp_path, data), TABLE)


def test_a_damaged_container_is_refused(tmp_path):
    path = tmp_path / "events.fdp"
    path.write_bytes(container(event(1))[:-1])
    with pytest.raises(scan.ScanError):
        scan.recorded(path, TABLE)


def test_fatal_always_fails_and_a_warning_fails_unless_allowed():
    seen = [scan.Seen(name, severity, 0.0, "realtime") for name, severity in TABLE.values()]
    assert [item.name for item in scan.failures(seen, {})] == [
        "ComCcsds.comQueue.QueueOverflow", "A.b.Bad", "A.b.Dead"
    ]
    allowed = {"ComCcsds.comQueue.QueueOverflow": ISSUE, "A.b.Dead": ISSUE}
    assert [item.name for item in scan.failures(seen, allowed)] == ["A.b.Bad", "A.b.Dead"]


def test_summary_counts_by_event_and_source():
    seen = [
        scan.Seen("A.b.Bad", "WARNING_HI", 0.0, "realtime"),
        scan.Seen("A.b.Bad", "WARNING_HI", 0.0, "x.fdp"),
        scan.Seen("A.b.Bad", "WARNING_HI", 0.0, "y.fdp"),
        scan.Seen("A.b.Fine", "ACTIVITY_HI", 0.0, "realtime"),
    ]
    assert scan.summary(seen) == {"WARNING_HI A.b.Bad (realtime)": 1, "WARNING_HI A.b.Bad (recorded)": 2}


def test_an_allowed_warning_names_its_issue(tmp_path):
    path = tmp_path / "known.yml"
    path.write_text(f"- event: A.b.Bad\n  issue: {ISSUE}\n  why: known\n")
    assert scan.load_allowed(path) == {"A.b.Bad": ISSUE}
    for text in ("- event: A.b.Bad\n  why: known\n", "- event: A.b.Bad\n  issue: later\n  why: known\n", "a: 1\n"):
        path.write_text(text)
        with pytest.raises(scan.ScanError):
            scan.load_allowed(path)


def test_a_pass_that_brought_nothing_is_known_only_with_the_halt_event_and_not_twice_running():
    from fprime_link_emulator.conduct import known

    halt = [scan.Seen(scan.HALT_EVENT, "WARNING_HI", 0.0, "realtime")]
    brought = {"pass": "a", "observed": {"files": 3}}
    nothing = {"pass": "b", "observed": {"files": 0}}
    assert scan.halted([], halt) == scan.halted([brought], halt) == scan.HALTED
    assert scan.halted([brought, {"pass": "m", "verdict": "missed"}], halt) == scan.HALTED
    assert scan.halted([brought], []) == ""
    assert scan.halted([brought, nothing], halt) == ""  # the second pass running that brought nothing fails
    shipped = Path(__file__).parents[2] / "Operational/OperationalDeployment/test/ops/known-warnings.yml"
    entries = known.load(shipped)
    for text in ("no data product came down in the pass", "no container of recorded events came down"):
        assert known.find(entries, "failure", f"test_x: {text}{scan.HALTED}: the closed time was not scanned")
        assert known.find(entries, "failure", f"test_x: {text}: the closed time was not scanned") is None
