module Operational {

  # ----------------------------------------------------------------------
  # Base ID Convention
  # ----------------------------------------------------------------------
  #
  # All Base IDs follow the 8-digit hex format: 0xDSSCCxxx
  #
  # Where:
  #   D   = Deployment digit (1 for this deployment)
  #   SS  = Subtopology digits (00 for main topology, 01-07 for subtopologies)
  #   CC  = Component digits (00, 01, 02, etc.)
  #   xxx = Reserved for internal component items (events, commands, telemetry)
  #
  # The fprime-sensors subtopologies use 0xD0000000 (Bmp280), 0xD1000000 (RpiCamera),
  # 0xE0000000 (MpuImu) and 0xF0000000 (NmeaGps).

  # ----------------------------------------------------------------------
  # Defaults
  # ----------------------------------------------------------------------

  module Default {
    constant QUEUE_SIZE = 10
    constant STACK_SIZE = 64 * 1024
  }

  # A full command queue is an assertion, and SAVE_TABLE holds the thread of a scheduler while commands sent
  # behind it wait. Each queue holds a SET_ROW for every row of its table, and 16 more commands
  module SchedulerQueue {
    constant seqScheduler = 64 + 16
    constant collectScheduler = 16 + 16
  }

  # ----------------------------------------------------------------------
  # Active component instances
  # ----------------------------------------------------------------------

  # 10Hz rate group (divisor 1 of the 10Hz base clock)
  instance rateGroup_10Hz: Svc.ActiveRateGroup base id 0x10001000 \
    queue size Default.QUEUE_SIZE \
    stack size Default.STACK_SIZE \
    priority 43

  # 1Hz rate group (divisor 10 of the 10Hz base clock)
  instance rateGroup_1Hz: Svc.ActiveRateGroup base id 0x10002000 \
    queue size Default.QUEUE_SIZE \
    stack size Default.STACK_SIZE \
    priority 42

  # 0.25Hz rate group (divisor 40 of the 10Hz base clock)
  instance rateGroup_0_25Hz: Svc.ActiveRateGroup base id 0x10003000 \
    queue size Default.QUEUE_SIZE \
    stack size Default.STACK_SIZE \
    priority 41

  @ Dispatches a sequence to the first available of wasmSeq1 and wasmSeq2
  instance seqDispatcher: Svc.SeqDispatcher base id 0x10004000 \
    queue size Default.QUEUE_SIZE \
    stack size Default.STACK_SIZE \
    priority 40

  @ First WebAssembly sequencer (spacewasm) of the seqDispatcher pool
  instance wasmSeq1: Svc.WasmSequencer base id 0x10005000 \
    queue size Default.QUEUE_SIZE \
    stack size Default.STACK_SIZE \
    priority 20 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    Operational::wasmSeq1.configure(Svc::WasmSequencer::Config(), mallocator);
    """
  }

  @ Second WebAssembly sequencer (spacewasm) of the seqDispatcher pool
  instance wasmSeq2: Svc.WasmSequencer base id 0x10007000 \
    queue size Default.QUEUE_SIZE \
    stack size Default.STACK_SIZE \
    priority 18 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    Operational::wasmSeq2.configure(Svc::WasmSequencer::Config(), mallocator);
    """
  }

  @ WebAssembly sequencer of seqScheduler. It is not in the seqDispatcher pool, so a sequence the
  @ scheduler starts always finds it free. Its priority is above the pool sequencers so that they
  @ cannot delay it.
  instance schedulerSeq: Svc.WasmSequencer base id 0x10008000 \
    queue size Default.QUEUE_SIZE \
    stack size Default.STACK_SIZE \
    priority 21 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    Operational::schedulerSeq.configure(Svc::WasmSequencer::Config(), mallocator);
    """
  }

  @ Pass scheduler: runs the start-up sequence and the start and end sequence of each pass on schedulerSeq, at
  @ the times of its table (seqSched.tbl unless the parameter TABLE_FILE names another file). Its tick is the
  @ 1 Hz rate group. 64 rows: the start-up row, then 4 days of at most 5 passes, 2 rows each, and spare.
  instance seqScheduler: Svc.SeqScheduler base id 0x10009000 \
    queue size SchedulerQueue.seqScheduler \
    stack size Default.STACK_SIZE \
    priority 22 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    Operational::seqScheduler.configure(Fw::String("seqSched.tbl"), 64, 1000000, mallocator);
    """
    phase Fpp.ToCpp.Phases.tearDownComponents """
    Operational::seqScheduler.cleanup();
    """
  }

  @ WebAssembly sequencer of collectScheduler, outside the seqDispatcher pool. A collection run holds it for
  @ hours, which is why the passes have their own (schedulerSeq).
  instance collectSeq: Svc.WasmSequencer base id 0x10019000 \
    queue size Default.QUEUE_SIZE \
    stack size Default.STACK_SIZE \
    priority 20 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    Operational::collectSeq.configure(Svc::WasmSequencer::Config(), mallocator);
    """
  }

  @ Collection scheduler: runs the daily collection sequence on collectSeq at the times of its table
  @ (collectSched.tbl unless the parameter TABLE_FILE names another file). 16 rows: 4 days of at most 4 runs.
  instance collectScheduler: Svc.SeqScheduler base id 0x1001A000 \
    queue size SchedulerQueue.collectScheduler \
    stack size Default.STACK_SIZE \
    priority 22 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    Operational::collectScheduler.configure(Fw::String("collectSched.tbl"), 16, 1000000, mallocator);
    """
    phase Fpp.ToCpp.Phases.tearDownComponents """
    Operational::collectScheduler.cleanup();
    """
  }

  @ Records the event packets as data products, with a priority ahead of the pictures (10)
  instance eventLoggerDp: Svc.ComLoggerDp base id 0x10006000 \
    queue size 100 \
    stack size Default.STACK_SIZE \
    priority 19 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    // Recording from start: 100 events per container, priority 5. A container that is not full is sent after
    // 120 s without an event
    Operational::eventLoggerDp.configure(true, 100, 5, 120);
    """
  }

  @ Records the recorded section of the telemetry packets as data products, with a priority behind the
  @ pictures (10)
  instance tlmLoggerDp: Svc.ComLoggerDp base id 0x1000A000 \
    queue size 100 \
    stack size Default.STACK_SIZE \
    priority 18 \
  {
    phase Fpp.ToCpp.Phases.configComponents """
    // Recording from start: 100 packets per container, priority 20. A container that is not full is sent after
    // 120 s without a packet: more than
    // the longest interval of the recorded telemetry (60 s), so that a quiet system fills its containers
    Operational::tlmLoggerDp.configure(true, 100, 20, 120);
    """
  }

  # ----------------------------------------------------------------------
  # Passive component instances
  # ----------------------------------------------------------------------

  instance chronoTime: Svc.ChronoTime base id 0x10010000

  instance rateGroupDriver: Svc.RateGroupDriver base id 0x10011000

  instance systemResources: Svc.SystemResources base id 0x10012000

  instance timer: Svc.LinuxTimer base id 0x10013000

  instance comDriver: Drv.TcpClient base id 0x10014000

  @ Com adapter between the TM/TC framing and the TCP driver, with a commanded link state: closed (the start-up
  @ state, parameter START_LINK), it refuses each frame as a radio with no link, and the downlink queues
  instance comStub: Operational.GatedComStub base id 0x10015000

  @ Event packets to the downlink queue and to eventLoggerDp
  instance eventSplitter: Svc.ComSplitter base id 0x10016000

  @ Stores BMP280 and IMU samples as data products
  instance sensorDataProducer: Components.SensorDataProducer base id 0x10018000

  @ Test source of data products in bursts, by command: loads the data product writer and catalog with
  @ products arriving together
  instance dpBurst: Operational.DpBurst base id 0x1001C000

  @ Counts the starts of the software in bootCount.dat, read and written once at start-up; the count is in the
  @ realtime Liveness packet, so the ground sees a restart at its next contact without any stored product
  instance bootCounter: Operational.BootCounter base id 0x1001B000 {
    phase Fpp.ToCpp.Phases.configComponents """
    Operational::bootCounter.configure(Fw::String("bootCount.dat"));
    """
  }

}
