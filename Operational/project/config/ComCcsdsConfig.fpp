module ComCcsdsConfig {
    #Base ID for the ComCcsds Subtopology, all components are offsets from this base ID
    constant BASE_ID = 0x02000000

    module QueueSizes {
        constant comQueue    = 50
        constant aggregator  = 10
    }

    module StackSizes {
        constant comQueue   = 64 * 1024
        constant aggregator = 64 * 1024
    }

    module Priorities {
        constant aggregator = 30
        constant comQueue   = 29
    }

    module CpuAffinities {
        constant aggregator = Os.TASK_DEFAULT
        constant comQueue   = Os.TASK_DEFAULT
    }

    # Queue configuration constants
    module QueueDepths {
        constant events      = 200
        constant tlm         = 500
        constant file        = 100
    }

    module QueuePriorities {
        constant events      = 0
        constant tlm         = 2
        constant file        = 1
    }

    @ Whether each queue drops its oldest message when full (true) or the incoming one (false). Events and
    @ telemetry queue while the downlink is closed (comStub), and the latest are wanted when it opens; a file
    @ PDU is lost either way, so the file queue keeps the default.
    module QueueDropOldest {
        constant events      = true
        constant tlm         = true
        constant file        = false
    }

    # Aggregator configuration constants
    module Aggregator {
        @ Size in bytes of every aggregate emitted by the aggregator instance: the TM Transfer Frame Data Field.
        @ Aggregates are always idle-filled to this size, including in the frame-less SpacePacket topology (where
        @ every flush, including a timeout flush carrying a single packet, costs this many bytes of link).
        @ Svc.Ccsds.TmFramer asserts unless it receives exactly Svc.Ccsds.TmDataFieldSize, so this must equal
        @ Svc.Ccsds.TmDataFieldSize unless a layer inserted between the aggregator and the framer adds bytes, in
        @ which case those bytes must be subtracted here (e.g. ComCcsdsSdls: Svc.Ccsds.TmDataFieldSize -
        @ Svc.Ccsds.SdlsSaIndexSize - encryptor overhead). Without spanning this must be at least
        @ Svc.ComAggregator.MIN_NON_SPANNING_AGGREGATION_SIZE; with packet spanning enabled it must not exceed
        @ 2046 (0x7FE), the TM First Header Pointer range. Both bounds are asserted by configure() at startup.
        constant aggregationSize = Svc.Ccsds.TmDataFieldSize
        @ Controls whether to span packets across transfer frames (see Svc.ComAggregator).
        @ Requires Svc.Ccsds.TmFramer as the transfer frame layer (sole consumer of FrameContext.firstHeaderPointer)
        @ and a ground deframer that reassembles spanned packets using the First Header Pointer.
        constant enablePacketSpanning = false
    }

    # Buffer management constants
    module BuffMgr {
        constant frameAccumulatorSize  = 2048
        constant commsBuffSize         = 2048
        constant commsFileBuffSize     = 3000
        # Project: CFDP (PrmDb.json: 24 PDUs per 1 Hz cycle on each channel, file queue depth 100) shares
        # this manager with the framers. The counts exceed the file queue depth so a picture downlink does
        # not starve telemetry of buffers.
        constant commsBuffCount        = 64
        constant commsFileBuffCount    = 128
        constant commsBuffMgrId        = 200
    }
}
