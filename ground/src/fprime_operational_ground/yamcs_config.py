"""YAMCS configuration of the operational deployment: the stock fprime-yamcs configuration plus a CFDP entity.

fprime-yamcs configures the F Prime file packet protocol only. The deployment transfers files by CFDP, so YAMCS
needs a CfdpService and the streams that carry its PDUs in the file APID. The configuration is derived from
the one of the installed fprime-yamcs at launch, so it follows that package instead of copying it.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import yaml

INSTANCE_FILE = "yamcs.fprime-project.yaml"
UNUSED_APID = 2046  # parks the F Prime file packet service, which would otherwise consume the CFDP PDUs
GROUND_ENTITY = 100
FLIGHT_ENTITY = 42

# A CFDP PDU travels in a space packet of APID 3 (files): downlink PDUs start at byte 8 of the packet, and
# the same 8 leading bytes are prepended on uplink.
CFDP_SQL = """\
create stream cfdp_in as select substring(packet, 8) as pdu from tm_realtime where extract_short(packet, 0) = 3
create stream cfdp_out (gentime TIMESTAMP, entityId long, seqNum int, pdu binary)
insert into tc_realtime select gentime, 'cfdp-service' as origin, seqNum, '/yamcs/cfdp/upload' as cmdName, unhex('1003C00000000003') + pdu as binary from cfdp_out
"""

CFDP_SERVICE = {
    "class": "org.yamcs.cfdp.CfdpService",
    "args": {
        "inStream": "cfdp_in",
        "outStream": "cfdp_out",
        "incomingBucket": "cfdpDown",
        "entityIdLength": 4,
        "sequenceNrLength": 4,
        "localEntities": [{"name": "ground", "id": GROUND_ENTITY}],
        "remoteEntities": [{"name": "operational", "id": FLIGHT_ENTITY}],
        "receiverFaultHandlers": {"AckLimitReached": "suspend"},
    },
}


def stock_directory() -> Path:
    import fprime_yamcs

    return Path(next(iter(fprime_yamcs.__path__))) / "yamcs" / "src" / "main" / "yamcs"


def has_cfdp(stock: Path | None = None) -> bool:
    """Whether the installed fprime-yamcs configuration already has the CFDP entity (releases after 0.2.4)."""
    stock = stock_directory() if stock is None else stock
    instance = yaml.safe_load((stock / "etc" / INSTANCE_FILE).read_text())
    return any(service.get("class") == CFDP_SERVICE["class"] for service in instance["services"])


def add_cfdp(instance: dict, sql_file: Path) -> dict:
    """Add the CFDP entity to an fprime-yamcs instance configuration."""
    for service in instance["services"]:
        if "fileApid" in service.get("args", {}):
            service["args"]["fileApid"] = UNUSED_APID
    instance["services"].append(CFDP_SERVICE)
    streams = instance["streamConfig"]
    # YAMCS creates the streams in the sorted order of these keys, and the statements of the SQL file need
    # tm_realtime and tc_realtime to exist: "TM" and "TC" sort before "sqlFile", "tm" and "tc" after it
    for key in ("tm", "tc"):
        if key in streams:
            streams[key.upper()] = streams.pop(key)
    streams["sqlFile"] = str(sql_file)
    return instance


def write(target: Path, stock: Path | None = None) -> Path:
    """Write the configuration directory to `target` and return it."""
    stock = stock_directory() if stock is None else stock
    etc = target / "etc"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(stock, target)
    sql_file = (etc / "cfdp.sql").resolve()
    sql_file.write_text(CFDP_SQL)
    instance_file = etc / INSTANCE_FILE
    instance = add_cfdp(yaml.safe_load(instance_file.read_text()), sql_file)
    instance_file.write_text(yaml.safe_dump(instance, sort_keys=False))
    return target
