"""Integration tests of OperationalDeployment through the F Prime GDS. See README.md."""

import json
import os
import time

import pytest
from fprime_gds.common.testing_fw import predicates

TIMEOUT_S = 10
HARDWARE = os.environ.get("OPERATIONAL_HARDWARE") == "1"
# Command string arguments hold FW_CMD_STRING_MAX_SIZE (200) characters
WASM = os.environ.get("OPERATIONAL_WASM", "checkout.wasm")
WAIT_WASM = os.environ.get("OPERATIONAL_WAIT_WASM", "wait.wasm")
# Path of a morning.wasm written for this run by test/int/compressed_pass.sh; the pass test is skipped without it
MORNING_WASM = os.environ.get("OPERATIONAL_MORNING_WASM")
# Row of the seqScheduler table the scheduler test writes: the last one
SCHEDULER_ROW = 63
# Time base of the deployment's time source (Svc.PosixTime)
TIME_BASE = "TB_WORKSTATION_TIME"
# Packet Version of Top/OperationalPackets.fppi
VERSION_PACKET_ID = 16
# Packet SensorDetail
SENSOR_DETAIL_PACKET_ID = 10
hardware = pytest.mark.skipif(not HARDWARE, reason="OPERATIONAL_HARDWARE is not 1")


def command(api, name, args=None, timeout=TIMEOUT_S):
    api.send_and_assert_command(name, args or [], max_delay=timeout)


@pytest.fixture(autouse=True, scope="module")
def open_link(fprime_test_api_session):
    """The downlink is closed at start-up (comStub parameter START_LINK): open it before the tests"""
    fprime_test_api = fprime_test_api_session
    fprime_test_api.send_command("Operational.comStub.SET_LINK", ["OPEN"])
    fprime_test_api.await_event("CdhCore.cmdDisp.OpCodeCompleted", timeout=TIMEOUT_S)


def test_link_closed_queues_the_downlink(fprime_test_api):
    """Closed, comStub lets nothing down and the events queue; opened, the queued events arrive in order"""
    fprime_test_api.clear_histories()
    fprime_test_api.send_command("Operational.comStub.SET_LINK", ["CLOSED"])
    time.sleep(3)  # the frame in the aggregator when the link closed goes out or is refused
    fprime_test_api.clear_histories()
    fprime_test_api.send_command("CdhCore.cmdDisp.CMD_NO_OP")
    assert fprime_test_api.await_event("CdhCore.cmdDisp.NoOpReceived", timeout=5) is None
    fprime_test_api.send_command("Operational.comStub.SET_LINK", ["OPEN"])
    fprime_test_api.assert_event_sequence(
        ["CdhCore.cmdDisp.NoOpReceived", "Operational.comStub.LinkOpened"], timeout=TIMEOUT_S
    )


def test_noop(fprime_test_api):
    """TC framing uplink, command dispatch and the event downlink over TM framing"""
    fprime_test_api.clear_histories()
    command(fprime_test_api, "CdhCore.cmdDisp.CMD_NO_OP")
    fprime_test_api.assert_event("CdhCore.cmdDisp.NoOpReceived", timeout=TIMEOUT_S)


def test_telemetry(fprime_test_api):
    """Telemetry downlink over TM framing"""
    fprime_test_api.clear_histories()
    command(fprime_test_api, "CdhCore.cmdDisp.CMD_NO_OP")
    fprime_test_api.assert_telemetry("CdhCore.cmdDisp.CommandsDispatched", timeout=TIMEOUT_S)


def test_boot_count(fprime_test_api):
    """The start count is in the realtime Liveness packet, with the status of its file"""
    count = fprime_test_api.assert_telemetry("Operational.bootCounter.BootCount", timeout=TIMEOUT_S).get_val()
    assert count >= 1
    status = fprime_test_api.assert_telemetry("Operational.bootCounter.Status", timeout=TIMEOUT_S).get_val()
    assert status in ("OK", "NEW_FILE")
    started = fprime_test_api.assert_telemetry("Operational.bootCounter.StartTime", timeout=TIMEOUT_S).get_val()
    assert 0 < started <= time.time()


@pytest.mark.parametrize("logger, priority", [("eventLoggerDp", 5), ("tlmLoggerDp", 20)])
def test_com_logger_dp(fprime_test_api, logger, priority):
    """Each recorder stores its packets (events, recorded telemetry) into data products that DpWriter stores"""
    fprime_test_api.clear_histories()
    command(fprime_test_api, f"Operational.{logger}.StartComDp", [5, priority])
    fprime_test_api.assert_event(f"Operational.{logger}.ComDpStarted", timeout=TIMEOUT_S)
    try:
        # A command produces events at once; recorded telemetry may take up to its 60 s heartbeat
        command(fprime_test_api, "CdhCore.cmdDisp.CMD_NO_OP")
        logged = fprime_test_api.get_telemetry_pred(
            f"Operational.{logger}.NumBuffersLogged", predicates.greater_than_or_equal_to(1)
        )
        fprime_test_api.await_telemetry(logged, start=0, timeout=90)
    finally:
        command(fprime_test_api, f"Operational.{logger}.StopComDp")
    fprime_test_api.assert_event("DataProducts.dpWriter.FileWritten", start=0, timeout=3 * TIMEOUT_S)


@hardware
def test_sensor_data_products(fprime_test_api):
    """SensorDataProducer stores BMP280 and IMU readings through the DataProducts subtopology"""
    fprime_test_api.clear_histories()
    command(fprime_test_api, "Operational.sensorDataProducer.START_SERIALIZING")
    try:
        fprime_test_api.assert_event("Operational.sensorDataProducer.DpStarted", timeout=TIMEOUT_S)
    finally:
        command(fprime_test_api, "Operational.sensorDataProducer.STOP_SERIALIZING")


def test_catalog(fprime_test_api):
    """DpCatalog builds a catalog of the stored products"""
    fprime_test_api.clear_histories()
    command(fprime_test_api, "DataProducts.dpCat.BUILD_CATALOG")
    # start=0: the event may arrive before the command is seen to complete
    fprime_test_api.assert_event("DataProducts.dpCat.CatalogBuildComplete", start=0, timeout=TIMEOUT_S)


def test_telemetry_packets(fprime_test_api):
    """TlmPacketizer downlinks groups 1 and 2 on change and group 3 on command only"""
    fprime_test_api.clear_histories()
    # Group 1 (health): memory use changes continuously
    fprime_test_api.assert_telemetry("Operational.systemResources.MEMORY_USED", timeout=TIMEOUT_S)
    # Group 2 (operations): the command count of fileManager changes with a command
    command(fprime_test_api, "FileHandlingCfdp.fileManager.FileSize", ["PrmDb.dat"])
    fprime_test_api.assert_telemetry("FileHandlingCfdp.fileManager.CommandsExecuted", timeout=TIMEOUT_S)
    # Group 3 (diagnostics) is not sent: the CPU core loads are written every second
    fprime_test_api.assert_telemetry_count(0, "Operational.systemResources.CPU_00")
    fprime_test_api.assert_telemetry_count(0, "CdhCore.version.FrameworkVersion")
    fprime_test_api.assert_telemetry_count(0, "MpuImu.imuManager.Reading")
    command(fprime_test_api, "CdhCore.tlmSend.SEND_PKT", [VERSION_PACKET_ID, "REALTIME"])
    fprime_test_api.assert_telemetry("CdhCore.version.FrameworkVersion", timeout=TIMEOUT_S)


def test_sequence_missing_file(fprime_test_api):
    """A sequencer of the seqDispatcher pool refuses a sequence file that does not exist"""
    fprime_test_api.clear_histories()
    fprime_test_api.send_command("Operational.seqDispatcher.RUN", ["no_such_sequence.wasm", "NO_BLOCK"])
    fprime_test_api.assert_event("Operational.wasmSeq1.FileOpenError", timeout=TIMEOUT_S)
    # The failed sequence must return the sequencer to the pool
    fprime_test_api.clear_histories()
    fprime_test_api.send_command("Operational.seqDispatcher.RUN", ["no_such_sequence.wasm", "NO_BLOCK"])
    fprime_test_api.assert_event("Operational.wasmSeq1.FileOpenError", timeout=TIMEOUT_S)


def test_sequence_dispatch(fprime_test_api):
    """seqDispatcher runs the checkout sequence on wasmSeq1: events, commands and a telemetry read.

    Without a camera the sequence fails at TAKE_IMAGE, after the dispatcher commands."""
    fprime_test_api.clear_histories()
    fprime_test_api.send_command("Operational.seqDispatcher.RUN", [WASM, "NO_BLOCK"])
    fprime_test_api.assert_event("Operational.wasmSeq1.SequenceStarting", timeout=TIMEOUT_S)
    fprime_test_api.assert_event("CdhCore.cmdDisp.NoOpStringReceived", ["hello from wasm"], timeout=TIMEOUT_S)
    if HARDWARE:
        fprime_test_api.assert_event("RpiCamera.rpiCameraManager.ImageCaptured", timeout=3 * TIMEOUT_S)
        fprime_test_api.assert_event("Operational.wasmSeq1.SequenceSucceeded", timeout=TIMEOUT_S)
    else:
        # The sequence has ended before the next test dispatches to wasmSeq1
        fprime_test_api.assert_event("Operational.wasmSeq1.SequencePanic", timeout=TIMEOUT_S)


def test_sequence_dispatch_concurrent(fprime_test_api):
    """Two sequences dispatched together run on wasmSeq1 and wasmSeq2; a third finds no sequencer"""
    fprime_test_api.clear_histories()
    for _ in range(3):
        fprime_test_api.send_command("Operational.seqDispatcher.RUN", [WAIT_WASM, "NO_BLOCK"])
    fprime_test_api.assert_event("Operational.wasmSeq1.SequenceStarting", timeout=TIMEOUT_S)
    fprime_test_api.assert_event("Operational.wasmSeq2.SequenceStarting", timeout=TIMEOUT_S)
    fprime_test_api.assert_event("Operational.seqDispatcher.NoAvailableSequencers", timeout=TIMEOUT_S)
    fprime_test_api.assert_event("Operational.wasmSeq1.SequenceSucceeded", timeout=2 * TIMEOUT_S)
    fprime_test_api.assert_event("Operational.wasmSeq2.SequenceSucceeded", timeout=2 * TIMEOUT_S)


def test_seq_scheduler(fprime_test_api):
    """seqScheduler runs a row at its time on schedulerSeq, which is outside the pool, while the pool is full"""
    fprime_test_api.clear_histories()
    fprime_test_api.send_command("CdhCore.cmdDisp.CMD_NO_OP")
    now = fprime_test_api.await_event("CdhCore.cmdDisp.NoOpReceived", timeout=TIMEOUT_S).get_time()
    due = {"timeBase": TIME_BASE, "timeContext": 0, "seconds": now.seconds + 2, "useconds": 0}
    row = [SCHEDULER_ROW, json.dumps(due), "ABSOLUTE", WAIT_WASM, "WAIT_FOR_RUNNING"]
    command(fprime_test_api, "Operational.seqScheduler.SET_ROW", row)
    command(fprime_test_api, "Operational.seqScheduler.SET_ROW_ENABLED", [SCHEDULER_ROW, "ENABLED"])
    for _ in range(2):
        fprime_test_api.send_command("Operational.seqDispatcher.RUN", [WAIT_WASM, "NO_BLOCK"])
    fprime_test_api.assert_event("Operational.wasmSeq2.SequenceStarting", timeout=TIMEOUT_S)
    fprime_test_api.assert_event("Operational.seqScheduler.SeqRun", timeout=2 * TIMEOUT_S)
    fprime_test_api.assert_event("Operational.schedulerSeq.SequenceSucceeded", timeout=2 * TIMEOUT_S)
    completed = fprime_test_api.assert_event("Operational.seqScheduler.SeqCompleted", timeout=TIMEOUT_S)
    assert "completed: OK" in completed.get_display_text()
    command(fprime_test_api, "Operational.seqScheduler.SET_ROW_ENABLED", [SCHEDULER_ROW, "DISABLED"])


@pytest.mark.skipif(MORNING_WASM is None, reason="OPERATIONAL_MORNING_WASM is not set")
def test_morning_sequence_schedules_a_pass(fprime_test_api):
    """The morning sequence writes the rows of a pass and of a collection run; the pass opens the link, starts the
    catalog, stops it and closes the link, and what was queued while closed arrives at the next opening"""
    # startup.wasm builds the catalog on a run with the table of the deployment; this run may have none
    fprime_test_api.send_command("DataProducts.dpCat.BUILD_CATALOG")
    time.sleep(3)
    fprime_test_api.clear_histories()
    fprime_test_api.send_command("Operational.comStub.SET_LINK", ["CLOSED"])
    time.sleep(3)
    fprime_test_api.clear_histories()
    # Upload is by CFDP in operations; here the file is already on board. Run by ground command.
    fprime_test_api.send_command("Operational.seqDispatcher.RUN", [MORNING_WASM, "NO_BLOCK"])
    # Nothing comes down until the start row opens the link; then the events queued since arrive in order
    fprime_test_api.assert_event_sequence(
        [
            "Operational.seqScheduler.TableSaved",
            "Operational.seqScheduler.SeqRun",
            "Operational.comStub.LinkOpened",
            "DataProducts.dpCat.CatalogXmitRangeStarted",
            "Operational.seqScheduler.SeqCompleted",
        ],
        timeout=150,
    )
    fprime_test_api.assert_event("Operational.collectScheduler.TableSaved", start=0, timeout=1)
    fprime_test_api.assert_event("Operational.collectScheduler.SeqRun", start=0, timeout=120)
    fprime_test_api.send_command("Operational.collectSeq.CANCEL")
    # The end row: the catalog stops and, 60 s later, the link closes. LinkClosed itself is in the refused frame
    fprime_test_api.clear_histories()
    fprime_test_api.assert_event("Operational.seqScheduler.SeqRun", timeout=120)
    time.sleep(75)
    fprime_test_api.clear_histories()
    fprime_test_api.send_command("CdhCore.cmdDisp.CMD_NO_OP")
    assert fprime_test_api.await_event("CdhCore.cmdDisp.NoOpReceived", timeout=5) is None
    # A product written after the pass: the event recorder closes its container. It must wait for the next pass
    # (a container just started may be empty, so a second one is started, filled by a no-op and closed)
    for name, args in (("StopComDp", []), ("StartComDp", [100, 5]), ("StopComDp", [])):
        fprime_test_api.send_command(f"Operational.eventLoggerDp.{name}", args)
        fprime_test_api.send_command("CdhCore.cmdDisp.CMD_NO_OP")
        time.sleep(3)
    time.sleep(5)
    fprime_test_api.send_command("Operational.comStub.SET_LINK", ["OPEN"])
    fprime_test_api.assert_event_sequence(
        ["CdhCore.cmdDisp.NoOpReceived", "DataProducts.dpWriter.FileWritten", "Operational.comStub.LinkOpened"],
        timeout=TIMEOUT_S,
    )
    time.sleep(5)
    names = [event.get_template().get_full_name() for event in fprime_test_api.get_event_test_history().retrieve()]
    for name in ("DataProducts.dpCat.SendingProduct", "DataProducts.dpCat.CatalogXmitRangeStarted"):
        assert name not in names, "the catalog restarted with the link closed"
    command(fprime_test_api, "Operational.eventLoggerDp.StartComDp", [100, 5])
    # The next pass starts the catalog: it is not already sending. The GDS has no CFDP entity, so the file
    # itself does not complete here; the bench run shows that
    # (the first file of the pass failed for that reason and the catalog halted; it is built again)
    command(fprime_test_api, "DataProducts.dpCat.BUILD_CATALOG")
    fprime_test_api.assert_event("DataProducts.dpCat.CatalogBuildComplete", timeout=TIMEOUT_S)
    fprime_test_api.clear_histories()
    command(fprime_test_api, "DataProducts.dpCat.START_XMIT_CATALOG", ["NO_WAIT", "False"])
    fprime_test_api.assert_event("DataProducts.dpCat.SendingProduct", timeout=TIMEOUT_S)
    command(fprime_test_api, "DataProducts.dpCat.STOP_XMIT_CATALOG")


@hardware
def test_camera(fprime_test_api):
    """RpiCameraManager takes a picture and DpWriter stores it"""
    fprime_test_api.clear_histories()
    command(fprime_test_api, "RpiCamera.rpiCameraManager.TAKE_IMAGE", timeout=3 * TIMEOUT_S)
    fprime_test_api.assert_event("RpiCamera.rpiCameraManager.ImageCaptured", timeout=TIMEOUT_S)
    fprime_test_api.assert_event("DataProducts.dpWriter.FileWritten", timeout=TIMEOUT_S)


@hardware
def test_sensors(fprime_test_api):
    """BMP280, MPU IMU and GPS readings are downlinked and physically plausible"""
    fprime_test_api.clear_histories()
    bmp = fprime_test_api.assert_telemetry("Bmp280.bmpManager.Reading", timeout=TIMEOUT_S).get_val()
    assert 80000 < bmp["pressure"] < 110000 and -20 < bmp["temperature"] < 60
    # The IMU and GPS readings are diagnostics (group 3), sent on command
    command(fprime_test_api, "CdhCore.tlmSend.SEND_PKT", [SENSOR_DETAIL_PACKET_ID, "REALTIME"])
    imu = fprime_test_api.assert_telemetry("MpuImu.imuManager.Reading", timeout=TIMEOUT_S).get_val()
    gravity = sum(imu["acceleration"][axis] ** 2 for axis in "xyz") ** 0.5
    assert 0.7 < gravity < 1.3
    gps = fprime_test_api.assert_telemetry("NmeaGps.gpsManager.Reading", timeout=TIMEOUT_S).get_val()
    assert -90 <= gps["latitude"] <= 90 and -180 <= gps["longitude"] <= 180


def test_dp_burst(fprime_test_api):
    """A burst of products arriving together is written and catalogued: no product is lost, flight goes on"""
    # The catalog is built, so that it takes each product as it is written
    fprime_test_api.clear_histories()
    command(fprime_test_api, "DataProducts.dpCat.BUILD_CATALOG")
    fprime_test_api.assert_event("DataProducts.dpCat.CatalogBuildComplete", start=0, timeout=3 * TIMEOUT_S)
    time.sleep(2)  # the events of the build are still arriving
    fprime_test_api.clear_histories()
    command(fprime_test_api, "Operational.dpBurst.BURST", [10, 4096, 20])
    complete = fprime_test_api.await_event("Operational.dpBurst.BurstComplete", start=0, timeout=TIMEOUT_S)
    # all 10 written; with 10 buffers free they go in the tick that started the burst
    assert complete is not None and complete.get_args()[1].val == 10, complete
    for name in ("DataProducts.dpWriter.FileWritten", "DataProducts.dpCat.DpFileAdded"):
        fprime_test_api.await_event_count(10, fprime_test_api.get_event_pred(name), start=0, timeout=TIMEOUT_S)
    command(fprime_test_api, "CdhCore.cmdDisp.CMD_NO_OP")
    for event in fprime_test_api.get_event_test_history().retrieve():
        assert str(event.get_severity()) != "EventSeverity.FATAL", event


def test_dp_burst_while_the_catalog_is_sent(fprime_test_api):
    """A burst written while DpCatalog is sending is added to the catalog being sent: flight goes on"""
    fprime_test_api.clear_histories()
    command(fprime_test_api, "Operational.comStub.SET_LINK", ["OPEN"])
    # A catalog left sending by an earlier test refuses the build: the stop is refused when none is
    fprime_test_api.send_command("DataProducts.dpCat.STOP_XMIT_CATALOG")
    time.sleep(2)
    command(fprime_test_api, "DataProducts.dpCat.BUILD_CATALOG")
    fprime_test_api.assert_event("DataProducts.dpCat.CatalogBuildComplete", start=0, timeout=3 * TIMEOUT_S)
    time.sleep(2)  # the events of the build are still arriving
    fprime_test_api.clear_histories()
    command(fprime_test_api, "DataProducts.dpCat.START_XMIT_CATALOG", ["NO_WAIT", "FALSE"])
    fprime_test_api.assert_event("DataProducts.dpCat.SendingProduct", start=0, timeout=TIMEOUT_S)
    command(fprime_test_api, "Operational.dpBurst.BURST", [10, 4096, 20])
    complete = fprime_test_api.await_event("Operational.dpBurst.BurstComplete", start=0, timeout=TIMEOUT_S)
    assert complete is not None and complete.get_args()[1].val == 10, complete
    fprime_test_api.await_event_count(
        10, fprime_test_api.get_event_pred("DataProducts.dpCat.DpFileAdded"), start=0, timeout=TIMEOUT_S
    )
    # The catalog was still being sent when the burst was written: the stop finds a transmission to stop
    command(fprime_test_api, "DataProducts.dpCat.STOP_XMIT_CATALOG")
    fprime_test_api.assert_event("DataProducts.dpCat.CatalogXmitStopped", start=0, timeout=TIMEOUT_S)
    fprime_test_api.assert_event_count(0, "DataProducts.dpCat.XmitNotActive")
    command(fprime_test_api, "CdhCore.cmdDisp.CMD_NO_OP")
    for event in fprime_test_api.get_event_test_history().retrieve():
        assert str(event.get_severity()) != "EventSeverity.FATAL", event


def test_dp_burst_of_the_most_products(fprime_test_api):
    """The largest burst (64 products of 64 KiB) takes every buffer, waits for them and completes"""
    fprime_test_api.clear_histories()
    command(fprime_test_api, "Operational.dpBurst.BURST", [64, 65536, 30])
    complete = fprime_test_api.await_event("Operational.dpBurst.BurstComplete", start=0, timeout=3 * TIMEOUT_S)
    assert complete is not None and complete.get_args()[1].val == 64, complete
    fprime_test_api.await_event_count(
        64, fprime_test_api.get_event_pred("DataProducts.dpWriter.FileWritten"), start=0, timeout=3 * TIMEOUT_S
    )
    command(fprime_test_api, "CdhCore.cmdDisp.CMD_NO_OP")
    for event in fprime_test_api.get_event_test_history().retrieve():
        assert str(event.get_severity()) != "EventSeverity.FATAL", event
