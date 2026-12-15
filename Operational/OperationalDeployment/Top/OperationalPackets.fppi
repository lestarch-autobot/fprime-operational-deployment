# Telemetry packets of Svc.TlmPacketizer (CdhCore.tlmSend). Every telemetry channel of the topology is
# either a member of a packet or listed under omit. A packet, with its 11 byte header, must fit in a com
# buffer (FW_COM_BUFFER_MAX_SIZE, 512 bytes). Groups: 1 housekeeping, 2 resources and data products,
# 3 versions.
telemetry packets OperationalPackets {

  @ Command dispatch, events, health, rate groups and sequence dispatch
  packet Cdh id 1 group 1 {
    CdhCore.cmdDisp.CommandsDispatched
    CdhCore.cmdDisp.CommandErrors
    CdhCore.cmdDisp.CommandsDropped
    CdhCore.events.EventsDropped
    CdhCore.$health.PingLateWarnings
    Operational.rateGroup_10Hz.RgMaxTime
    Operational.rateGroup_10Hz.RgCycleSlips
    Operational.rateGroup_1Hz.RgMaxTime
    Operational.rateGroup_1Hz.RgCycleSlips
    Operational.rateGroup_0_25Hz.RgMaxTime
    Operational.rateGroup_0_25Hz.RgCycleSlips
    Operational.seqDispatcher.dispatchedCount
    Operational.seqDispatcher.errorCount
    Operational.seqDispatcher.sequencersAvailable
    Operational.seqDispatcher.canceledCount
    FileHandlingCfdp.prmDb.PrmFileLoadRecords
    FileHandlingCfdp.prmDb.PrmFileLoadStatus
  }

  @ Downlink queue, communication buffers and file management
  packet Comm id 2 group 1 {
    ComCcsds.comQueue.comQueueDepth
    ComCcsds.comQueue.buffQueueDepth
    ComCcsds.comQueue.comIngressDropped
    ComCcsds.comQueue.buffIngressDropped
    ComCcsds.comQueue.comManagedDropped
    ComCcsds.comQueue.buffManagedDropped
    ComCcsds.commsBufferManager.TotalBuffs
    ComCcsds.commsBufferManager.CurrBuffs
    ComCcsds.commsBufferManager.HiBuffs
    ComCcsds.commsBufferManager.NoBuffs
    ComCcsds.commsBufferManager.EmptyBuffs
    FileHandlingCfdp.fileManager.CommandsExecuted
    FileHandlingCfdp.fileManager.Errors
  }

  @ CFDP channel counters
  packet Cfdp id 3 group 1 {
    FileHandlingCfdp.cfdpManager.ChannelTelemetry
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

  @ First sequencer of the seqDispatcher pool
  packet WasmSeq1 id 4 group 1 {
    Operational.wasmSeq1.ControllerState
    Operational.wasmSeq1.InterpreterState
    Operational.wasmSeq1.SequencesSucceeded
    Operational.wasmSeq1.SequencesFailed
    Operational.wasmSeq1.SequencesCancelled
    Operational.wasmSeq1.CommandsDispatched
    Operational.wasmSeq1.CommandsFailed
    Operational.wasmSeq1.LastTrapReason
    Operational.wasmSeq1.SeqName
  }

  @ Second sequencer of the seqDispatcher pool
  packet WasmSeq2 id 5 group 1 {
    Operational.wasmSeq2.ControllerState
    Operational.wasmSeq2.InterpreterState
    Operational.wasmSeq2.SequencesSucceeded
    Operational.wasmSeq2.SequencesFailed
    Operational.wasmSeq2.SequencesCancelled
    Operational.wasmSeq2.CommandsDispatched
    Operational.wasmSeq2.CommandsFailed
    Operational.wasmSeq2.LastTrapReason
    Operational.wasmSeq2.SeqName
  }

  @ Sequencer of the sequence scheduler
  packet SchedulerSeq id 6 group 1 {
    Operational.schedulerSeq.ControllerState
    Operational.schedulerSeq.InterpreterState
    Operational.schedulerSeq.SequencesSucceeded
    Operational.schedulerSeq.SequencesFailed
    Operational.schedulerSeq.SequencesCancelled
    Operational.schedulerSeq.CommandsDispatched
    Operational.schedulerSeq.CommandsFailed
    Operational.schedulerSeq.LastTrapReason
    Operational.schedulerSeq.SeqName
  }

  @ Sequence scheduler
  packet SeqScheduler id 15 group 1 {
    Operational.seqScheduler.NextRow
    Operational.seqScheduler.NextTimeDue
    Operational.seqScheduler.TableLoaded
    Operational.seqScheduler.Enabled
    Operational.seqScheduler.LastExecutedRow
    Operational.seqScheduler.RunningRow
    Operational.seqScheduler.RowsWaiting
    Operational.seqScheduler.RowsPending
    Operational.seqScheduler.RowsExecuted
    Operational.seqScheduler.RowsSkipped
  }

  @ BMP280, IMU, GPS and camera
  packet Sensors id 7 group 1 {
    Bmp280.bmpManager.Reading
    Bmp280.bmpDriver.SPI_Bytes
    MpuImu.imuManager.Reading
    NmeaGps.gpsManager.Reading
    NmeaGps.driver.BytesSent
    NmeaGps.driver.BytesRecv
    NmeaGps.bufferManager.TotalBuffs
    NmeaGps.bufferManager.CurrBuffs
    NmeaGps.bufferManager.HiBuffs
    NmeaGps.bufferManager.NoBuffs
    NmeaGps.bufferManager.EmptyBuffs
    RpiCamera.rpiCameraManager.ImagesCaptured
    RpiCamera.rpiCameraManager.CaptureFailures
    RpiCamera.rpiCameraManager.LastImageSize
    Operational.sensorDataProducer.DpActive
  }

  @ Data product catalog, manager, writer, compression buffers and com logger
  packet DataProducts id 8 group 2 {
    DataProducts.dpCat.CatalogDps
    DataProducts.dpCat.DpsSent
    DataProducts.dpMgr.NumSuccessfulAllocations
    DataProducts.dpMgr.NumFailedAllocations
    DataProducts.dpMgr.NumDataProducts
    DataProducts.dpMgr.NumBytes
    DataProducts.dpWriter.NumBuffersReceived
    DataProducts.dpWriter.NumBytesWritten
    DataProducts.dpWriter.NumSuccessfulWrites
    DataProducts.dpWriter.NumFailedWrites
    DataProducts.dpWriter.NumErrors
    DataProducts.dpWriter.ProcOverrideState
    DataProducts.dpWriter.ProcOverrideMask
    DataProducts.dpBufferManager.TotalBuffs
    DataProducts.dpBufferManager.CurrBuffs
    DataProducts.dpBufferManager.HiBuffs
    DataProducts.dpBufferManager.NoBuffs
    DataProducts.dpBufferManager.EmptyBuffs
    DataProducts.dpBufferAccumulator.BA_NumQueuedBuffers
    DpCompression.dpZLibCompressorBufferManager.TotalBuffs
    DpCompression.dpZLibCompressorBufferManager.CurrBuffs
    DpCompression.dpZLibCompressorBufferManager.HiBuffs
    DpCompression.dpZLibCompressorBufferManager.NoBuffs
    DpCompression.dpZLibCompressorBufferManager.EmptyBuffs
    Operational.comLoggerDp.LoggingEnabled
    Operational.comLoggerDp.NumBuffersLogged
    Operational.comLoggerDp.NumBuffersDropped
    Operational.comLoggerDp.NumQueueDrops
  }

  @ CPU, memory and storage of the host
  packet SystemResources id 9 group 2 {
    Operational.systemResources.MEMORY_TOTAL
    Operational.systemResources.MEMORY_USED
    Operational.systemResources.NON_VOLATILE_TOTAL
    Operational.systemResources.NON_VOLATILE_FREE
    Operational.systemResources.CPU
    Operational.systemResources.CPU_00
    Operational.systemResources.CPU_01
    Operational.systemResources.CPU_02
    Operational.systemResources.CPU_03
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

  @ Framework and project versions
  packet Version id 10 group 3 {
    CdhCore.version.FrameworkVersion
    CdhCore.version.ProjectVersion
  }

  @ Library versions
  packet LibraryVersions id 11 group 3 {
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
  packet CustomVersions1 id 12 group 3 {
    CdhCore.version.CustomVersion01
    CdhCore.version.CustomVersion02
    CdhCore.version.CustomVersion03
    CdhCore.version.CustomVersion04
    CdhCore.version.CustomVersion05
  }

  @ Custom versions 6 to 10
  packet CustomVersions2 id 13 group 3 {
    CdhCore.version.CustomVersion06
    CdhCore.version.CustomVersion07
    CdhCore.version.CustomVersion08
    CdhCore.version.CustomVersion09
    CdhCore.version.CustomVersion10
  }

  @ Send configuration of the packetizer itself
  packet Telemetry id 14 group 2 {
    CdhCore.tlmSend.GroupConfigs
    CdhCore.tlmSend.SectionEnabled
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
}
