from pathlib import Path

import yaml

from fprime_operational_ground import yamcs_config

STOCK = """\
services:
  - class: org.yamcs.archive.XtceTmRecorder
  - class: com.example.myproject.FprimeFilePacketService
    args:
      inStream: tm_realtime
      fileApid: 3
      uplinkChunkSize: ${FPRIME_UPLINK_CHUNK_SIZE:512}
streamConfig:
  tm:
    - name: tm_realtime
"""


def test_write_adds_the_cfdp_entity_to_the_stock_configuration(tmp_path: Path):
    stock = tmp_path / "stock"
    (stock / "etc").mkdir(parents=True)
    (stock / "etc" / yamcs_config.INSTANCE_FILE).write_text(STOCK)
    (stock / "etc" / "yamcs.yaml").write_text("services: []\n")

    target = yamcs_config.write(tmp_path / "out", stock)

    instance = yaml.safe_load((target / "etc" / yamcs_config.INSTANCE_FILE).read_text())
    services = {service["class"]: service.get("args", {}) for service in instance["services"]}
    cfdp = services["org.yamcs.cfdp.CfdpService"]
    assert cfdp["localEntities"] == [{"name": "ground", "id": 100}]
    assert cfdp["remoteEntities"] == [{"name": "operational", "id": 42}]
    assert cfdp["incomingBucket"] == "cfdpDown"
    file_service = services["com.example.myproject.FprimeFilePacketService"]
    assert file_service["fileApid"] != 3
    assert file_service["uplinkChunkSize"] == "${FPRIME_UPLINK_CHUNK_SIZE:512}"
    sql = Path(instance["streamConfig"]["sqlFile"])
    assert sql.is_absolute() and sql.parent == (target / "etc").resolve()
    assert "extract_short(packet, 0) = 3" in sql.read_text()
    assert "unhex('1003C00000000003')" in sql.read_text()
    assert "TM" in instance["streamConfig"] and "tm" not in instance["streamConfig"]
    assert (target / "etc" / "yamcs.yaml").is_file()
