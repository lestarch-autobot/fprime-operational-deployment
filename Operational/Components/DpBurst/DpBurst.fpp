module Operational {

    @ First record of a burst product: places the product in its burst
    struct DpBurstHeader {
        burst: U32 @< Number of the burst since start-up, from 1
        index: U16 @< Number of this product in the burst, from 0
        count: U16 @< Products commanded for the burst
    }

    @ Why a BURST command was refused
    enum DpBurstRefusal {
        COUNT @< The count is 0 or above the maximum
        SIZE @< The size is 0 or above the maximum
        BUSY @< A burst is being written
    }

    @ Test source of data products in bursts: on command it writes a number of products of a given size as
    @ fast as product buffers are available, to load the data product writer and catalog with products arriving
    @ together. Every limit is fixed: the count, the size and the time a burst may wait for a buffer.
    passive component DpBurst {

        @ Rate group tick: writes the products of the burst in progress for which a buffer is available
        guarded input port run: Svc.Sched

        @ Start a burst. Refused while a burst is being written.
        guarded command BURST(
            count: U16 @< Products to write, 1 to 64
            $size: U32 @< Fill bytes in each product, 1 to 65536
            $priority: FwDpPriorityType @< Catalog priority of the products: a lower number is sent first
        )

        @ End the burst in progress; products already written stay
        guarded command STOP

        @ A burst was started
        event BurstStarted(
            burst: U32 @< Number of the burst
            count: U16 @< Products commanded
            $size: U32 @< Fill bytes in each product
            $priority: FwDpPriorityType @< Catalog priority
        ) severity activity high format "Burst {}: {} products of {} bytes at priority {}"

        @ Every product of the burst was handed to the data product writer
        event BurstComplete(
            burst: U32 @< Number of the burst
            count: U16 @< Products written
            ticks: U32 @< Rate group ticks the burst took
            bufferWaits: U32 @< Ticks of those that ended for want of a product buffer
        ) severity activity high format "Burst {} complete: {} products in {} ticks, {} ended waiting for a buffer"

        @ No product buffer became available for too long: the burst was given up
        event BurstAborted(
            burst: U32 @< Number of the burst
            written: U16 @< Products written
            count: U16 @< Products commanded
        ) severity warning high format "Burst {} given up without a product buffer: {} of {} products written"

        @ The burst was ended by command
        event BurstStopped(
            burst: U32 @< Number of the burst
            written: U16 @< Products written
            count: U16 @< Products commanded
        ) severity activity high format "Burst {} stopped: {} of {} products written"

        @ A BURST command was refused
        event BurstRefused(
            reason: DpBurstRefusal @< Why
        ) severity warning low format "Burst refused: {}"

        @ Bursts started since start-up
        telemetry Bursts: U32

        @ Products handed to the data product writer since start-up
        telemetry ProductsWritten: U32

        @ Products of the burst in progress still to write; 0 when no burst is in progress
        telemetry Remaining: U16

        @ Ticks, since start-up, that ended for want of a product buffer
        telemetry BufferWaits: U32

        @ Places the product in its burst
        product record Header: DpBurstHeader id 0

        @ Fill bytes: the values 0 to 255 repeating, in records of up to 256 bytes
        product record Fill: U8 array id 1

        @ One product of a burst
        product container Burst id 0 default priority 20

        time get port timeCaller
        command recv port cmdIn
        command reg port cmdRegOut
        command resp port cmdResponseOut
        text event port logTextOut
        event port logOut
        telemetry port tlmOut
        product get port productGetOut
        product send port productSendOut
    }
}
