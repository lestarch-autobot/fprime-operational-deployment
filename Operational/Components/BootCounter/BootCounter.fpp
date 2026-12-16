module Operational {

    @ Result of counting the start in the boot count file
    enum BootCountStatus {
        NOT_COUNTED @< configure was not called
        OK @< The stored count was read, incremented and stored
        NEW_FILE @< There was no file: the count starts at 1
        INVALID_FILE @< The file was read and is short, long or fails its check: the count starts again at 1
        READ_FAILED @< The file exists and could not be read: the count is not known (0), the file is left as it is
        STORE_FAILED @< The count could not be stored: the next start will report this count again
    }

    @ Counts the starts of the software. The count is kept in a file that is read, incremented and written
    @ once, at start-up; afterwards the count is held in memory and reported in telemetry, so that the ground
    @ sees a restart in realtime telemetry at its next contact.
    passive component BootCounter {

        @ Rate group tick: reports the count
        sync input port run: Svc.Sched

        @ The start was counted
        event BootCounted(
            count: U32 @< Starts counted, this one included
            status: BootCountStatus @< Result of counting it in the file
        ) severity activity high format "Start {} counted: {}"

        @ The start was not counted in the file
        event BootCountNotStored(
            count: U32 @< Count reported for this start
            status: BootCountStatus @< Reason
        ) severity warning high format "Start {} not stored: {}"

        @ Starts counted, this one included
        telemetry BootCount: U32

        @ Result of counting this start in the file
        telemetry Status: BootCountStatus

        @ Time of the first run after this start, in seconds: differs at each start, with or without the file
        telemetry StartTime: U32

        time get port timeCaller
        text event port logTextOut
        event port logOut
        telemetry port tlmOut
    }
}
