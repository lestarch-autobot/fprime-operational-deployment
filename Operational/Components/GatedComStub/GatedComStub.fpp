module Operational {

    @ State of the downlink
    enum LinkState {
        CLOSED @< Frames are refused, as by a radio that reports no link
        OPEN @< Frames are sent to the driver
    }

    @ Communication adapter between the framing stack and a synchronous byte stream driver, with a commanded
    @ link state. A fork of Svc.ComStub: closed, it refuses each frame and reports FAILURE, so that the stack
    @ above it queues; opened, it reports SUCCESS once if a failure was reported. The uplink is always passed.
    passive component GatedComStub {
        import Svc.Com

        import Drv.ByteStreamDriverClient

        @ Open or close the downlink
        sync command SET_LINK(
            $state: LinkState @< State to set
        )

        @ State of the downlink at start-up
        param START_LINK: LinkState default LinkState.CLOSED

        @ The downlink was opened
        event LinkOpened(
            framesRefused: U32 @< Frames refused while the downlink was closed
        ) severity activity high format "Downlink opened: {} frames refused while closed"

        @ The downlink was closed
        event LinkClosed severity activity high format "Downlink closed"

        @ State of the downlink
        telemetry Link: LinkState

        @ Frames refused since start-up because the downlink was closed
        telemetry FramesRefused: U32

        @ Frames the driver failed to send since start-up
        telemetry FramesFailed: U32

        time get port timeCaller
        command reg port cmdRegOut
        command recv port cmdIn
        command resp port cmdResponseOut
        text event port logTextOut
        event port logOut
        telemetry port tlmOut
        param get port prmGetOut
        param set port prmSetOut
    }
}
