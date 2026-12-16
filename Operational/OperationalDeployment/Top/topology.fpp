module Operational {

  # ----------------------------------------------------------------------
  # Symbolic constants for port numbers
  # ----------------------------------------------------------------------

  enum Ports_RateGroups {
    rateGroup_10Hz
    rateGroup_1Hz
    rateGroup_0_25Hz
  }

  @ Port index of each data product producer on DataProducts.dpMgr. DpManager answers on
  @ the index a request arrived on, and the standard subtopology connects index 0 only.
  enum Ports_DataProducts {
    camera
    sensorDataProducer
    eventLoggerDp
    tlmLoggerDp
    seqScheduler
    collectScheduler
    dpBurst
  }

  @ Index of each sequencer on seqDispatcher
  enum Ports_Sequencers {
    wasmSeq1
    wasmSeq2
  }

  @ Outputs of the event splitter
  enum Ports_ComSplitter {
    downlink
    eventLoggerDp
  }

  deployment topology OperationalDeployment {

  # ----------------------------------------------------------------------
  # Subtopology imports
  # ----------------------------------------------------------------------
    import CdhCore.Subtopology
    import ComCcsds.FramingSubtopology
    import DataProducts.Subtopology
    import DpCompression.Subtopology
    import FileHandlingCfdp.Subtopology
    import Bmp280.Subtopology
    import MpuImu.Subtopology
    import NmeaGps.Subtopology
    import RpiCamera.Subtopology

  # ----------------------------------------------------------------------
  # Instances used in the topology
  # ----------------------------------------------------------------------
    instance chronoTime
    instance rateGroup_10Hz
    instance rateGroup_1Hz
    instance rateGroup_0_25Hz
    instance rateGroupDriver
    instance systemResources
    instance timer
    instance comDriver
    instance comStub
    instance bootCounter
    instance dpBurst
    instance seqDispatcher
    instance wasmSeq1
    instance wasmSeq2
    instance schedulerSeq
    instance seqScheduler
    instance collectSeq
    instance collectScheduler
    instance eventLoggerDp
    instance tlmLoggerDp
    instance eventSplitter
    instance sensorDataProducer

  # ----------------------------------------------------------------------
  # Pattern graph specifiers
  # ----------------------------------------------------------------------

    command connections instance CdhCore.cmdDisp
    event connections instance CdhCore.events
    telemetry connections instance CdhCore.tlmSend
    text event connections instance CdhCore.textLogger
    health connections instance CdhCore.$health
    param connections instance FileHandlingCfdp.prmDb
    time connections instance chronoTime

  # ----------------------------------------------------------------------
  # Direct graph specifiers
  # ----------------------------------------------------------------------

    connections ComCcsds_CdhCore {
      # Core events to the communication queue and to eventLoggerDp
      CdhCore.events.PktSend -> eventSplitter.comIn
      eventSplitter.comOut[Ports_ComSplitter.downlink] -> ComCcsds.comQueue.comPacketQueueIn[ComCcsds.Ports_ComPacketQueue.EVENTS]
      # Realtime section of the telemetry packets to the communication queue
      CdhCore.tlmSend.PktSend[Svc.TelemetrySection.REALTIME] -> ComCcsds.comQueue.comPacketQueueIn[ComCcsds.Ports_ComPacketQueue.TELEMETRY]

      # Router to Command Dispatcher
      ComCcsds.fprimeRouter.commandOut -> CdhCore.cmdDisp.seqCmdBuff
      CdhCore.cmdDisp.seqCmdStatus -> ComCcsds.fprimeRouter.cmdResponseIn
    }

    connections ComLogger {
      eventSplitter.comOut[Ports_ComSplitter.eventLoggerDp] -> eventLoggerDp.comIn
      # Recorded section of the telemetry packets
      CdhCore.tlmSend.PktSend[Svc.TelemetrySection.RECORDED] -> tlmLoggerDp.comIn
    }

    connections ComCcsds_FileHandlingCfdp {
      # CFDP PDUs to the communication queue
      FileHandlingCfdp.cfdpManager.dataOut[0] -> ComCcsds.comQueue.bufferQueueIn[ComCcsds.Ports_ComBufferQueue.FILE]
      ComCcsds.comQueue.bufferReturnOut[ComCcsds.Ports_ComBufferQueue.FILE] -> FileHandlingCfdp.cfdpManager.dataReturnIn[0]

      # Router to CFDP
      ComCcsds.fprimeRouter.fileOut -> FileHandlingCfdp.cfdpManager.dataIn[0]
      FileHandlingCfdp.cfdpManager.dataInReturn[0] -> ComCcsds.fprimeRouter.fileBufferReturnIn

      # CFDP PDU buffers
      FileHandlingCfdp.cfdpManager.bufferAllocate[0] -> ComCcsds.commsBufferManager.bufferGetCallee
      FileHandlingCfdp.cfdpManager.bufferDeallocate[0] -> ComCcsds.commsBufferManager.bufferSendIn

      # CFDP channel 1. CfdpManager has Cfdp.NumChannels (2) channels and accepts commands on each, and it
      # asserts when a commanded channel has unconnected ports. ComCcsds has one file queue and one file
      # route, so channel 1 shares the downlink queue and buffer pool of channel 0. Its buffers return on
      # dataReturnIn[0], which gives them back to the same pool. Uplinked PDUs all arrive on channel 0, so
      # channel 1 supports unacknowledged (class 1) downlink only.
      FileHandlingCfdp.cfdpManager.dataOut[1] -> ComCcsds.comQueue.bufferQueueIn[ComCcsds.Ports_ComBufferQueue.FILE]
      FileHandlingCfdp.cfdpManager.dataInReturn[1] -> ComCcsds.fprimeRouter.fileBufferReturnIn
      FileHandlingCfdp.cfdpManager.bufferAllocate[1] -> ComCcsds.commsBufferManager.bufferGetCallee
      FileHandlingCfdp.cfdpManager.bufferDeallocate[1] -> ComCcsds.commsBufferManager.bufferSendIn
    }

    connections Communications {
      # ComDriver buffer allocations
      comDriver.allocate      -> ComCcsds.commsBufferManager.bufferGetCallee
      comDriver.deallocate    -> ComCcsds.commsBufferManager.bufferSendIn

      # TM/TC framing <-> ComStub (Downlink)
      ComCcsds.FramingSubtopology.dataOut -> comStub.dataIn
      comStub.dataReturnOut               -> ComCcsds.FramingSubtopology.dataReturnIn
      comStub.comStatusOut                -> ComCcsds.FramingSubtopology.comStatusIn

      # ComStub <-> TM/TC framing (Uplink)
      comStub.dataOut                           -> ComCcsds.FramingSubtopology.dataIn
      ComCcsds.FramingSubtopology.dataReturnOut -> comStub.dataReturnIn

      # ComDriver <-> ComStub (Uplink)
      comDriver.$recv             -> comStub.drvReceiveIn
      comStub.drvReceiveReturnOut -> comDriver.recvReturnIn

      # ComStub <-> ComDriver (Downlink)
      comStub.drvSendOut -> comDriver.$send
      comDriver.ready    -> comStub.drvConnected
    }

    connections FileHandlingCfdp_DataProducts {
      # Data Products to CFDP
      DataProducts.dpCat.fileOut -> FileHandlingCfdp.cfdpManager.fileIn
      FileHandlingCfdp.cfdpManager.fileDoneOut -> DataProducts.dpCat.fileDone
    }

    connections DataProducts {
      # RpiCamera images
      RpiCamera.Subtopology.productGetOut -> DataProducts.dpMgr.productGetIn[Ports_DataProducts.camera]
      RpiCamera.Subtopology.productSendOut -> DataProducts.dpMgr.productSendIn[Ports_DataProducts.camera]
      RpiCamera.Subtopology.containerReturnOut -> DataProducts.dpBufferManager.bufferSendIn

      # BMP280 and IMU samples
      sensorDataProducer.productGetOut -> DataProducts.dpMgr.productGetIn[Ports_DataProducts.sensorDataProducer]
      sensorDataProducer.productSendOut -> DataProducts.dpMgr.productSendIn[Ports_DataProducts.sensorDataProducer]
      DataProducts.dpMgr.bufferGetOut[Ports_DataProducts.sensorDataProducer] -> DataProducts.dpBufferManager.bufferGetCallee
      DataProducts.dpMgr.productSendOut[Ports_DataProducts.sensorDataProducer] -> DataProducts.dpBufferAccumulator.bufferSendInFill

      # Recorded events
      eventLoggerDp.productGetOut -> DataProducts.dpMgr.productGetIn[Ports_DataProducts.eventLoggerDp]
      eventLoggerDp.productSendOut -> DataProducts.dpMgr.productSendIn[Ports_DataProducts.eventLoggerDp]
      DataProducts.dpMgr.bufferGetOut[Ports_DataProducts.eventLoggerDp] -> DataProducts.dpBufferManager.bufferGetCallee
      DataProducts.dpMgr.productSendOut[Ports_DataProducts.eventLoggerDp] -> DataProducts.dpBufferAccumulator.bufferSendInFill

      # Recorded telemetry
      tlmLoggerDp.productGetOut -> DataProducts.dpMgr.productGetIn[Ports_DataProducts.tlmLoggerDp]
      tlmLoggerDp.productSendOut -> DataProducts.dpMgr.productSendIn[Ports_DataProducts.tlmLoggerDp]
      DataProducts.dpMgr.bufferGetOut[Ports_DataProducts.tlmLoggerDp] -> DataProducts.dpBufferManager.bufferGetCallee
      DataProducts.dpMgr.productSendOut[Ports_DataProducts.tlmLoggerDp] -> DataProducts.dpBufferAccumulator.bufferSendInFill

      # Sequence schedule table dumps
      seqScheduler.productGetOut -> DataProducts.dpMgr.productGetIn[Ports_DataProducts.seqScheduler]
      seqScheduler.productSendOut -> DataProducts.dpMgr.productSendIn[Ports_DataProducts.seqScheduler]
      DataProducts.dpMgr.bufferGetOut[Ports_DataProducts.seqScheduler] -> DataProducts.dpBufferManager.bufferGetCallee
      DataProducts.dpMgr.productSendOut[Ports_DataProducts.seqScheduler] -> DataProducts.dpBufferAccumulator.bufferSendInFill

      # Test bursts of products
      dpBurst.productGetOut -> DataProducts.dpMgr.productGetIn[Ports_DataProducts.dpBurst]
      dpBurst.productSendOut -> DataProducts.dpMgr.productSendIn[Ports_DataProducts.dpBurst]
      DataProducts.dpMgr.bufferGetOut[Ports_DataProducts.dpBurst] -> DataProducts.dpBufferManager.bufferGetCallee
      DataProducts.dpMgr.productSendOut[Ports_DataProducts.dpBurst] -> DataProducts.dpBufferAccumulator.bufferSendInFill

      collectScheduler.productGetOut -> DataProducts.dpMgr.productGetIn[Ports_DataProducts.collectScheduler]
      collectScheduler.productSendOut -> DataProducts.dpMgr.productSendIn[Ports_DataProducts.collectScheduler]
      DataProducts.dpMgr.bufferGetOut[Ports_DataProducts.collectScheduler] -> DataProducts.dpBufferManager.bufferGetCallee
      DataProducts.dpMgr.productSendOut[Ports_DataProducts.collectScheduler] -> DataProducts.dpBufferAccumulator.bufferSendInFill
    }

    connections Sensors {
      Bmp280.bmpManager.bmpDataPush -> sensorDataProducer.bmpDataIn
      MpuImu.imuManager.imuDataPush -> sensorDataProducer.imuDataIn

      # Not connected and not exported by NmeaGps.Subtopology
      NmeaGps.driver.allocate -> NmeaGps.bufferManager.bufferGetCallee
      NmeaGps.driver.deallocate -> NmeaGps.bufferManager.bufferSendIn
    }

    connections RateGroups {
      # timer to drive rate group
      timer.CycleOut -> rateGroupDriver.CycleIn

      # 10Hz rate group
      rateGroupDriver.CycleOut[Ports_RateGroups.rateGroup_10Hz] -> rateGroup_10Hz.CycleIn
      rateGroup_10Hz.RateGroupMemberOut[0] -> ComCcsds.comQueue.run
      rateGroup_10Hz.RateGroupMemberOut[1] -> ComCcsds.aggregator.timeout
      rateGroup_10Hz.RateGroupMemberOut[2] -> CdhCore.cmdDisp.run
      rateGroup_10Hz.RateGroupMemberOut[3] -> wasmSeq1.checkTimers
      rateGroup_10Hz.RateGroupMemberOut[4] -> wasmSeq2.checkTimers
      rateGroup_10Hz.RateGroupMemberOut[5] -> schedulerSeq.checkTimers
      rateGroup_10Hz.RateGroupMemberOut[6] -> Bmp280.bmpManager.run
      rateGroup_10Hz.RateGroupMemberOut[7] -> MpuImu.imuManager.run
      rateGroup_10Hz.RateGroupMemberOut[8] -> collectSeq.checkTimers
      rateGroup_10Hz.RateGroupMemberOut[9] -> dpBurst.run

      # 1Hz rate group
      rateGroupDriver.CycleOut[Ports_RateGroups.rateGroup_1Hz] -> rateGroup_1Hz.CycleIn
      rateGroup_1Hz.RateGroupMemberOut[0] -> CdhCore.tlmSend.Run
      rateGroup_1Hz.RateGroupMemberOut[1] -> CdhCore.$health.Run
      rateGroup_1Hz.RateGroupMemberOut[2] -> CdhCore.events.run
      rateGroup_1Hz.RateGroupMemberOut[3] -> systemResources.run
      rateGroup_1Hz.RateGroupMemberOut[4] -> FileHandlingCfdp.cfdpManager.run1Hz
      rateGroup_1Hz.RateGroupMemberOut[5] -> FileHandlingCfdp.fileManager.schedIn
      rateGroup_1Hz.RateGroupMemberOut[6] -> eventLoggerDp.schedIn
      rateGroup_1Hz.RateGroupMemberOut[7] -> wasmSeq1.writeTelemetry
      rateGroup_1Hz.RateGroupMemberOut[8] -> wasmSeq2.writeTelemetry
      rateGroup_1Hz.RateGroupMemberOut[9] -> schedulerSeq.writeTelemetry
      rateGroup_1Hz.RateGroupMemberOut[10] -> seqScheduler.run
      rateGroup_1Hz.RateGroupMemberOut[11] -> tlmLoggerDp.schedIn
      rateGroup_1Hz.RateGroupMemberOut[12] -> collectSeq.writeTelemetry
      rateGroup_1Hz.RateGroupMemberOut[13] -> collectScheduler.run

      # 0.25Hz rate group
      rateGroupDriver.CycleOut[Ports_RateGroups.rateGroup_0_25Hz] -> rateGroup_0_25Hz.CycleIn
      rateGroup_0_25Hz.RateGroupMemberOut[0] -> ComCcsds.commsBufferManager.schedIn
      rateGroup_0_25Hz.RateGroupMemberOut[1] -> DataProducts.dpBufferManager.schedIn
      rateGroup_0_25Hz.RateGroupMemberOut[2] -> DataProducts.dpWriter.schedIn
      rateGroup_0_25Hz.RateGroupMemberOut[3] -> DataProducts.dpMgr.schedIn
      rateGroup_0_25Hz.RateGroupMemberOut[4] -> NmeaGps.bufferManager.schedIn
      rateGroup_0_25Hz.RateGroupMemberOut[5] -> DpCompression.dpZLibCompressorBufferManager.schedIn
      rateGroup_0_25Hz.RateGroupMemberOut[6] -> bootCounter.run
    }

    connections Sequencers {
      # seqDispatcher pool. The port index is the sequencer index reported by seqDispatcher.
      seqDispatcher.seqRunOut[Ports_Sequencers.wasmSeq1] -> wasmSeq1.seqRunIn
      seqDispatcher.seqCancelOut[Ports_Sequencers.wasmSeq1] -> wasmSeq1.seqCancelIn
      wasmSeq1.seqStartOut -> seqDispatcher.seqStartIn[Ports_Sequencers.wasmSeq1]
      wasmSeq1.seqDoneOut -> seqDispatcher.seqDoneIn[Ports_Sequencers.wasmSeq1]

      seqDispatcher.seqRunOut[Ports_Sequencers.wasmSeq2] -> wasmSeq2.seqRunIn
      seqDispatcher.seqCancelOut[Ports_Sequencers.wasmSeq2] -> wasmSeq2.seqCancelIn
      wasmSeq2.seqStartOut -> seqDispatcher.seqStartIn[Ports_Sequencers.wasmSeq2]
      wasmSeq2.seqDoneOut -> seqDispatcher.seqDoneIn[Ports_Sequencers.wasmSeq2]

      # Commands, telemetry and parameters of each sequencer
      wasmSeq1.cmdOut -> CdhCore.cmdDisp.seqCmdBuff
      CdhCore.cmdDisp.seqCmdStatus -> wasmSeq1.cmdResponseIn
      wasmSeq1.getTlmChan -> CdhCore.tlmSend.TlmGet
      wasmSeq1.getParam -> FileHandlingCfdp.prmDb.getPrm

      wasmSeq2.cmdOut -> CdhCore.cmdDisp.seqCmdBuff
      CdhCore.cmdDisp.seqCmdStatus -> wasmSeq2.cmdResponseIn
      wasmSeq2.getTlmChan -> CdhCore.tlmSend.TlmGet
      wasmSeq2.getParam -> FileHandlingCfdp.prmDb.getPrm

      # seqScheduler runs its table on schedulerSeq, which is not connected to seqDispatcher
      seqScheduler.seqRunOut -> schedulerSeq.seqRunIn
      seqScheduler.seqCancelOut -> schedulerSeq.seqCancelIn
      schedulerSeq.seqDoneOut -> seqScheduler.seqDoneIn

      schedulerSeq.cmdOut -> CdhCore.cmdDisp.seqCmdBuff
      CdhCore.cmdDisp.seqCmdStatus -> schedulerSeq.cmdResponseIn
      schedulerSeq.getTlmChan -> CdhCore.tlmSend.TlmGet
      schedulerSeq.getParam -> FileHandlingCfdp.prmDb.getPrm

      # collectScheduler runs its table on collectSeq, which is not connected to seqDispatcher
      collectScheduler.seqRunOut -> collectSeq.seqRunIn
      collectScheduler.seqCancelOut -> collectSeq.seqCancelIn
      collectSeq.seqDoneOut -> collectScheduler.seqDoneIn

      collectSeq.cmdOut -> CdhCore.cmdDisp.seqCmdBuff
      CdhCore.cmdDisp.seqCmdStatus -> collectSeq.cmdResponseIn
      collectSeq.getTlmChan -> CdhCore.tlmSend.TlmGet
      collectSeq.getParam -> FileHandlingCfdp.prmDb.getPrm
    }

    include "OperationalPackets.fppi"

    connections DpCompression {
      # DpWriter calls processing port n for a container with bit n of its processing types set
      # (Fw.DpCfg.ProcType.PROC_TYPE_ZLIB_DEFLATE is bit 0)
      DataProducts.dpWriter.procBufferSendOut[0] -> DpCompression.dpCompressProc.procRequest
    }

  }

}
