"""Scan for events that fail a pass: FATAL and WARNING_HI, realtime and recorded, less the known ones.

Recorded events are the records of the ComLoggerDp container of events: a sentry and the event packet as it
would go down (descriptor U16, event identifier U32, time base U16, context U8, seconds U32, microseconds U32).
A known warning is allowed only with the issue that reports it (known-warnings.yml).
"""

from __future__ import annotations

import dataclasses
import json
import struct
from pathlib import Path

import yaml

from . import products

FAILING = ("FATAL", "WARNING_HI")
SENTRY = 0xDEADBEEF
PACKET_DESCRIPTOR_LOG = 2  # ComCfg.Apid.FW_PACKET_LOG
RECORD = struct.Struct(">IQ")  # record identifier, byte count (FwSizeStoreType)
EVENT = struct.Struct(">IHIHBII")  # sentry, descriptor, identifier, time base, context, seconds, microseconds


class ScanError(Exception):
    """The allowed list or a recorded container cannot be read."""


@dataclasses.dataclass(frozen=True)
class Seen:
    name: str
    severity: str
    seconds: float
    source: str  # "realtime" or the file of the record


def severities(dictionary: Path) -> dict[int, tuple[str, str]]:
    """Event identifier to (name, severity), from the topology dictionary."""
    events = json.loads(Path(dictionary).read_text(encoding="utf-8"))["events"]
    return {event["id"]: (event["name"], event["severity"]) for event in events}


def load_allowed(path: Path) -> dict[str, str]:
    """Allowed event name to the issue that reports it. Every entry names an issue."""
    entries = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    if not isinstance(entries, list):
        raise ScanError(f"{path}: expected a list of entries")
    allowed = {}
    for entry in entries:
        if isinstance(entry, dict) and set(entry) == {"failure", "issue", "why"}:
            continue  # a known failure of a test: the soak report reads it, no event is allowed by it
        if not isinstance(entry, dict) or set(entry) != {"event", "issue", "why"}:
            raise ScanError(f"{path}: an entry holds exactly event or failure, issue and why: {entry!r}")
        if not str(entry["issue"]).startswith("https://"):
            raise ScanError(f"{path}: {entry['event']}: issue must be the address of the issue")
        allowed[str(entry["event"])] = str(entry["issue"])
    return allowed


def recorded(path: Path, table: dict[int, tuple[str, str]]) -> list[Seen]:
    """Events of one recorded container of events, in the order recorded."""
    try:
        data = products.parse(Path(path).read_bytes()).data
    except products.ProductError as error:
        raise ScanError(f"{path}: {error}") from None
    seen, offset = [], 0
    while offset < len(data):
        if offset + RECORD.size > len(data):
            raise ScanError(f"{path}: a record header is cut at byte {offset}")
        _, size = RECORD.unpack_from(data, offset)
        offset += RECORD.size
        if size < EVENT.size or offset + size > len(data):
            raise ScanError(f"{path}: a record of {size} bytes at byte {offset} does not hold an event")
        sentry, descriptor, identifier, _, _, seconds, microseconds = EVENT.unpack_from(data, offset)
        offset += size
        if sentry != SENTRY or descriptor != PACKET_DESCRIPTOR_LOG:
            raise ScanError(f"{path}: a record is not an event packet (sentry {sentry:#x}, descriptor {descriptor})")
        name, severity = table.get(identifier, (f"unknown event {identifier:#x}", "FATAL"))
        seen.append(Seen(name, severity, seconds + microseconds / 1e6, Path(path).name))
    return seen


def check_allowed(allowed: dict[str, str], table: dict[int, tuple[str, str]]) -> None:
    """Every allowed name is a WARNING_HI event of the dictionary: a misspelt name allows nothing, silently."""
    warnings = {name for name, severity in table.values() if severity == "WARNING_HI"}
    wrong = sorted(set(allowed) - warnings)
    if wrong:
        raise ScanError(f"allowed warnings that are not WARNING_HI events of the dictionary: {wrong}")


def failures(seen: list[Seen], allowed: dict[str, str]) -> list[Seen]:
    """The events that fail a pass: FATAL always, WARNING_HI unless allowed."""
    return [
        item
        for item in seen
        if item.severity == "FATAL" or (item.severity == "WARNING_HI" and item.name not in allowed)
    ]


# The catalog reports the file it could not send with this event, and sends no more in the pass
HALT_EVENT = "DataProducts.dpCat.DpFileXmitError"
HALTED = ": the catalog halted on a failed transfer"


def halted(records: list[dict], realtime: list[Seen]) -> str:
    """Said of a pass that brought nothing when the catalog reported a failed transfer in it: the catalog
    then sends no more in the pass. known-warnings.yml lets exactly this text through, by its issue.
    Not said twice running: the event tells that a transfer failed, not why, so a ground that takes no
    file at all fails from its second pass on. `records` are those of the passes before."""
    seen = any(event.name == HALT_EVENT for event in realtime)
    before = [record["observed"] for record in records if "files" in (record.get("observed") or {})]
    again = bool(before) and not before[-1]["files"]
    return HALTED if seen and not again else ""


def summary(seen: list[Seen]) -> dict[str, int]:
    """Count of each failing-severity event by name and source kind, for the record of the pass."""
    counts: dict[str, int] = {}
    for item in seen:
        if item.severity in FAILING:
            key = f"{item.severity} {item.name} ({'realtime' if item.source == 'realtime' else 'recorded'})"
            counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))
