# Telemetry packets of Svc.TlmPacketizer (CdhCore.tlmSend). Every telemetry channel of the topology is
# either a member of a packet or listed under omit. A packet, with its 11 byte header, must fit in a com
# buffer (FW_COM_BUFFER_MAX_SIZE, 512 bytes).
#
# Groups, by what the ground must see to judge the health of the system:
#   1 health:      error counts, resource allocations, rate group times and liveness
#   2 operations:  sequencing, file transfer, data product and sensor status; throttled
#   3 diagnostics: versions, configuration and raw detail; not sent until commanded
# The rates of each group, realtime and recorded, are in Operational/project/config/TlmPacketizerCfg.fpp.
telemetry packets OperationalPackets {

  # --------------------------------------------------------------------
  # Group 1: health
  # --------------------------------------------------------------------

  @ Error and drop counts of every service
  packet Errors id 1 group 1 {
    CdhCore.cmdDisp.CommandErrors
    CdhCore.cmdDisp.CommandsDropped
    Operational.comStub.FramesFailed
    CdhCore.events.EventsDropped
    CdhCore.$health.PingLateWarnings
    Operational.rateGroup_10Hz.RgCycleSlips
    Operational.rateGroup_1Hz.RgCycleSlips
    Operational.rateGroup_0_25Hz.RgCycleSlips
    ComCcsds.comQueue.comIngressDropped
    ComCcsds.comQueue.buffIngressDropped
    ComCcsds.comQueue.comManagedDropped
    ComCcsds.comQueue.buffManagedDropped
    FileHandlingCfdp.fileManager.Errors
    FileHandlingCfdp.prmDb.PrmFileLoadStatus
    DataProducts.dpMgr.NumFailedAllocations
    DataProducts.dpWriter.NumFailedWrites
    DataProducts.dpWriter.NumErrors
    Operational.eventLoggerDp.NumBuffersDropped
    Operational.tlmLoggerDp.NumBuffersDropped
    Operational.eventLoggerDp.NumQueueDrops
    Operational.tlmLoggerDp.NumQueueDrops
    RpiCamera.rpiCameraManager.CaptureFailures
    Operational.seqDispatcher.errorCount
    Operational.seqScheduler.RowsSkipped
    Operational.collectScheduler.RowsSkipped
    Operational.wasmSeq1.SequencesFailed
    Operational.wasmSeq1.CommandsFailed
    Operational.wasmSeq1.LastTrapReason
    Operational.wasmSeq2.SequencesFailed
    Operational.wasmSeq2.CommandsFailed
    Operational.wasmSeq2.LastTrapReason
    Operational.schedulerSeq.SequencesFailed
    Operational.collectSeq.SequencesFailed
    Operational.schedulerSeq.CommandsFailed
    Operational.collectSeq.CommandsFailed
    Operational.schedulerSeq.LastTrapReason
    Operational.collectSeq.LastTrapReason
  }

  @ Buffer manager allocations, queue depths, catalog slots, memory, storage and processor load
  packet Resources id 2 group 1 {
    ComCcsds.commsBufferManager.CurrBuffs
    ComCcsds.commsBufferManager.HiBuffs
    ComCcsds.commsBufferManager.NoBuffs
    ComCcsds.commsBufferManager.EmptyBuffs
    DataProducts.dpBufferManager.CurrBuffs
    DataProducts.dpBufferManager.HiBuffs
    DataProducts.dpBufferManager.NoBuffs
    DataProducts.dpBufferManager.EmptyBuffs
    DpCompression.dpZLibCompressorBufferManager.CurrBuffs
    DpCompression.dpZLibCompressorBufferManager.HiBuffs
    DpCompression.dpZLibCompressorBufferManager.NoBuffs
    DpCompression.dpZLibCompressorBufferManager.EmptyBuffs
    NmeaGps.bufferManager.CurrBuffs
    NmeaGps.bufferManager.HiBuffs
    NmeaGps.bufferManager.NoBuffs
    NmeaGps.bufferManager.EmptyBuffs
    ComCcsds.comQueue.comQueueDepth
    ComCcsds.comQueue.buffQueueDepth
    DataProducts.dpBufferAccumulator.BA_NumQueuedBuffers
    DataProducts.dpCat.CatalogDps
    Operational.systemResources.MEMORY_USED
    Operational.systemResources.NON_VOLATILE_FREE
    Operational.systemResources.CPU
  }

  @ Greatest execution time of each rate group
  packet RateGroups id 3 group 1 {
    Operational.rateGroup_10Hz.RgMaxTime
    Operational.rateGroup_1Hz.RgMaxTime
    Operational.rateGroup_0_25Hz.RgMaxTime
  }

  @ Evidence that commanding, sequencing, the scheduler and the camera are alive
  packet Liveness id 4 group 1 {
    Operational.bootCounter.BootCount
    Operational.bootCounter.Status
    Operational.bootCounter.StartTime
    CdhCore.cmdDisp.CommandsDispatched
    Operational.comStub.Link
    Operational.comStub.FramesRefused
    Operational.seqDispatcher.sequencersAvailable
    Operational.wasmSeq1.ControllerState
    Operational.wasmSeq1.InterpreterState
    Operational.wasmSeq2.ControllerState
    Operational.wasmSeq2.InterpreterState
    Operational.schedulerSeq.ControllerState
    Operational.collectSeq.ControllerState
    Operational.schedulerSeq.InterpreterState
    Operational.collectSeq.InterpreterState
    Operational.seqScheduler.Enabled
    Operational.collectScheduler.Enabled
    Operational.seqScheduler.TableLoaded
    Operational.collectScheduler.TableLoaded
    Operational.seqScheduler.RunningRow
    Operational.collectScheduler.RunningRow
    Operational.seqScheduler.RowsExecuted
    Operational.collectScheduler.RowsExecuted
    RpiCamera.rpiCameraManager.ImagesCaptured
    Operational.eventLoggerDp.LoggingEnabled
    Operational.tlmLoggerDp.LoggingEnabled
    Operational.sensorDataProducer.DpActive
    CdhCore.tlmSend.SectionEnabled
  }

  # --------------------------------------------------------------------
  # Group 2: operations
  # --------------------------------------------------------------------

  @ Sequence counts of the dispatcher and the three sequencers
  packet Sequencing id 5 group 2 {
    Operational.seqDispatcher.dispatchedCount
    Operational.seqDispatcher.canceledCount
    Operational.wasmSeq1.SequencesSucceeded
    Operational.wasmSeq1.SequencesCancelled
    Operational.wasmSeq1.CommandsDispatched
    Operational.wasmSeq2.SequencesSucceeded
    Operational.wasmSeq2.SequencesCancelled
    Operational.wasmSeq2.CommandsDispatched
    Operational.schedulerSeq.SequencesSucceeded
    Operational.collectSeq.SequencesSucceeded
    Operational.schedulerSeq.SequencesCancelled
    Operational.collectSeq.SequencesCancelled
    Operational.schedulerSeq.CommandsDispatched
    Operational.collectSeq.CommandsDispatched
  }

  @ Sequence scheduler table position
  packet SeqScheduler id 6 group 2 {
    Operational.seqScheduler.NextRow
    Operational.collectScheduler.NextRow
    Operational.seqScheduler.NextTimeDue
    Operational.collectScheduler.NextTimeDue
    Operational.seqScheduler.LastExecutedRow
    Operational.collectScheduler.LastExecutedRow
    Operational.seqScheduler.RowsWaiting
    Operational.collectScheduler.RowsWaiting
    Operational.seqScheduler.RowsPending
    Operational.collectScheduler.RowsPending
  }

  @ CFDP channel counters, with the CFDP error counts, and file management
  packet Cfdp id 7 group 2 {
    FileHandlingCfdp.cfdpManager.ChannelTelemetry
    FileHandlingCfdp.fileManager.CommandsExecuted
  }

  @ Data product catalog, manager, writer and com logger throughput
  packet DataProducts id 8 group 2 {
    DataProducts.dpCat.DpsSent
    DataProducts.dpMgr.NumSuccessfulAllocations
    DataProducts.dpMgr.NumDataProducts
    DataProducts.dpMgr.NumBytes
    DataProducts.dpWriter.NumBuffersReceived
    DataProducts.dpWriter.NumBytesWritten
    DataProducts.dpWriter.NumSuccessfulWrites
    Operational.eventLoggerDp.NumBuffersLogged
    Operational.tlmLoggerDp.NumBuffersLogged
    Operational.dpBurst.Bursts
    Operational.dpBurst.ProductsWritten
    Operational.dpBurst.Remaining
    Operational.dpBurst.BufferWaits
    RpiCamera.rpiCameraManager.LastImageSize
  }

  @ Ambient temperature and pressure; the capture sequence reads this channel on board
  packet Environment id 9 group 2 {
    Bmp280.bmpManager.Reading
  }

  # --------------------------------------------------------------------
  # Group 3: diagnostics
  # --------------------------------------------------------------------

  @ IMU and GPS readings and driver byte counts
  packet SensorDetail id 10 group 3 {
    MpuImu.imuManager.Reading
    NmeaGps.gpsManager.Reading
    NmeaGps.driver.BytesSent
    NmeaGps.driver.BytesRecv
    Bmp280.bmpDriver.SPI_Bytes
  }

  @ Processor load of each core of the Raspberry Pi
  packet CpuCores id 11 group 3 {
    Operational.systemResources.CPU_00
    Operational.systemResources.CPU_01
    Operational.systemResources.CPU_02
    Operational.systemResources.CPU_03
  }

  @ Values fixed at start-up: pool sizes, totals, parameter load and the packetizer configuration
  packet Configuration id 12 group 3 {
    ComCcsds.commsBufferManager.TotalBuffs
    DataProducts.dpBufferManager.TotalBuffs
    DpCompression.dpZLibCompressorBufferManager.TotalBuffs
    NmeaGps.bufferManager.TotalBuffs
    Operational.systemResources.MEMORY_TOTAL
    Operational.systemResources.NON_VOLATILE_TOTAL
    FileHandlingCfdp.prmDb.PrmFileLoadRecords
    DataProducts.dpWriter.ProcOverrideState
    DataProducts.dpWriter.ProcOverrideMask
    CdhCore.tlmSend.GroupConfigs
    FileHandlingCfdp.cfdpManager.PRM_LOCAL_EID
    FileHandlingCfdp.cfdpManager.PRM_OUTGOING_FILE_CHUNK_SIZE
    FileHandlingCfdp.cfdpManager.PRM_RX_CRC_CALC_BYTES_PER_CYCLE
    FileHandlingCfdp.cfdpManager.PRM_POST_INACTIVITY_SEND_RETRIES
    FileHandlingCfdp.cfdpManager.PRM_FILE_IN_DEFAULT_CHANNEL
    FileHandlingCfdp.cfdpManager.PRM_FILE_IN_DEFAULT_DEST_ENTITY_ID
    FileHandlingCfdp.cfdpManager.PRM_FILE_IN_DEFAULT_CLASS
    FileHandlingCfdp.cfdpManager.PRM_FILE_IN_DEFAULT_KEEP
    FileHandlingCfdp.cfdpManager.PRM_FILE_IN_DEFAULT_PRIORITY
  }

  @ Name of the sequence last run by the first pooled sequencer
  packet WasmSeq1Name id 13 group 3 {
    Operational.wasmSeq1.SeqName
  }

  @ Name of the sequence last run by the second pooled sequencer
  packet WasmSeq2Name id 14 group 3 {
    Operational.wasmSeq2.SeqName
  }

  @ Name of the sequence last run by the scheduler's sequencer
  packet SchedulerSeqName id 15 group 3 {
    Operational.schedulerSeq.SeqName
  }

  @ Name of the sequence last run by the collection scheduler's sequencer
  packet CollectSeqName id 20 group 3 {
    Operational.collectSeq.SeqName
  }

  @ Framework and project versions
  packet Version id 16 group 3 {
    CdhCore.version.FrameworkVersion
    CdhCore.version.ProjectVersion
  }

  @ Library versions
  packet LibraryVersions id 17 group 3 {
    CdhCore.version.LibraryVersion01
    CdhCore.version.LibraryVersion02
    CdhCore.version.LibraryVersion03
    CdhCore.version.LibraryVersion04
    CdhCore.version.LibraryVersion05
    CdhCore.version.LibraryVersion06
    CdhCore.version.LibraryVersion07
    CdhCore.version.LibraryVersion08
    CdhCore.version.LibraryVersion09
    CdhCore.version.LibraryVersion10
  }

  @ Custom versions 1 to 5
  packet CustomVersions1 id 18 group 3 {
    CdhCore.version.CustomVersion01
    CdhCore.version.CustomVersion02
    CdhCore.version.CustomVersion03
    CdhCore.version.CustomVersion04
    CdhCore.version.CustomVersion05
  }

  @ Custom versions 6 to 10
  packet CustomVersions2 id 19 group 3 {
    CdhCore.version.CustomVersion06
    CdhCore.version.CustomVersion07
    CdhCore.version.CustomVersion08
    CdhCore.version.CustomVersion09
    CdhCore.version.CustomVersion10
  }

} omit {
  # Unused custom version slots
  CdhCore.version.CustomVersion11
  CdhCore.version.CustomVersion12
  CdhCore.version.CustomVersion13
  CdhCore.version.CustomVersion14
  CdhCore.version.CustomVersion15
  CdhCore.version.CustomVersion16
  CdhCore.version.CustomVersion17
  CdhCore.version.CustomVersion18
  CdhCore.version.CustomVersion19
  CdhCore.version.CustomVersion20
  CdhCore.version.CustomVersion21
  CdhCore.version.CustomVersion22
  CdhCore.version.CustomVersion23
  CdhCore.version.CustomVersion24
  CdhCore.version.CustomVersion25
  CdhCore.version.CustomVersion26
  CdhCore.version.CustomVersion27
  CdhCore.version.CustomVersion28
  CdhCore.version.CustomVersion29
  CdhCore.version.CustomVersion30
  CdhCore.version.CustomVersion31
  CdhCore.version.CustomVersion32
  # 1648 bytes: larger than a com buffer. The values are those of PrmDb.json.
  FileHandlingCfdp.cfdpManager.PRM_CHANNEL_CONFIG
  # The Raspberry Pi has four cores
  Operational.systemResources.CPU_04
  Operational.systemResources.CPU_05
  Operational.systemResources.CPU_06
  Operational.systemResources.CPU_07
  Operational.systemResources.CPU_08
  Operational.systemResources.CPU_09
  Operational.systemResources.CPU_10
  Operational.systemResources.CPU_11
  Operational.systemResources.CPU_12
  Operational.systemResources.CPU_13
  Operational.systemResources.CPU_14
  Operational.systemResources.CPU_15
}
