# ======================================================================
# TlmPacketizerCfg.fpp
# Copy of lib/fprime/Svc/TlmPacketizer/config/TlmPacketizerConfig at the submodule revision; only the group
# configurations at the end differ.
# Constants and types for configuring TlmPacketizer (sections, groups, send ports, packet offset and membership pool index types)
# ======================================================================
@ The type of an offset within a telemetry packet buffer.
@ Deliberately defined here (global scope) rather than in FpConfig.fpp so that
@ projects which override FpConfig.fpp continue to build without adding it.
type FwTlmPacketizeOffsetType = U16

@ The type of a packet index stored in the membership pool.
@ Must represent 0..MAX_PACKETIZER_PACKETS-1.
type FwTlmPacketizePacketIndexType = U8

@ The type of an index into the membership pool.
@ Must represent 0..MAX_PACKETIZER_MEMBERSHIPS.
type FwTlmPacketizePoolIndexType = U16

module Svc {
    @ Configurable enum supporting multiple resampled telemetry sections
    @ Each section creates output indices for each telemetry group
    enum TelemetrySection {
        # REALTIME is a project-selected name. Default configuration uses REALTIME as this is a common section
        REALTIME, @< OPTIONAL: realtime telemetry downlink through communication stack
        # RECORDED is a project-selected name. Default configuration uses RECORDED as this is a common section
        RECORDED, @< OPTIONAL: recorded telemetry stored on disk for later retrieval
        NUM_SECTIONS,     @< REQUIRED: Counter, leave as last element.
    }

    @ Maximum number of packets the packetizer can be configured with
    constant MAX_PACKETIZER_PACKETS = 50

    @ Greatest packet group
    constant MAX_CONFIGURABLE_TLMPACKETIZER_GROUP = 3

    constant NUM_CONFIGURABLE_TLMPACKETIZER_GROUPS = MAX_CONFIGURABLE_TLMPACKETIZER_GROUP + 1

    @ Number of telemetry output (send) ports. These ports are all the outputs. Each section/group uses the configuration
    @ TELEMETRY_SEND_PORTS to determine which port to send based on the group and section.
    @
    @ This default configuration uses one port per section
    constant TELEMETRY_SEND_PORTS = TelemetrySection.NUM_SECTIONS

    @ Telemetry Output Ports - 2D array of [Section][Group] FwIndexType indicating which port to send telemetry on for a given
    @ section/group. The values must be greater than or equal to 0 and less than TELEMETRY_SEND_PORTS.
    @
    @ This default configuration sends all telemetry on port 0 restoring the original TlmPacketizer behavior.
    constant TELEMETRY_SEND_PORT_MAPPING = [
        [0, 0, 0, 0],
        [1, 1, 1, 1],
    ]

    @ Default configuration for section ENABLED states. In the default configuration, all sections start ENABLED.
    constant TELEMETRY_SECTION_ENABLED_DEFAULTS = [Fw.Enabled.ENABLED, Fw.Enabled.ENABLED]

    @ Group without packets: on change, with no thresholds
    constant DEFAULT_GROUP_CONFIG = { sendState = TlmSendState.INHERIT_FROM_PARENT, rates = { rateLogic = RateLogic.ON_CHANGE_MIN, min = 0, max = 0 } }

    @ Diagnostics (group 3) are sent in neither section until commanded (SET_LEVEL 3, CONFIGURE_GROUP_SEND or SEND_PKT).
    @ Once the group is enabled, a packet is sent when written, 10 s apart or more.
    constant DIAGNOSTICS_GROUP_CONFIG = { sendState = TlmSendState.SEND_NEVER, rates = { rateLogic = RateLogic.ON_CHANGE_MIN, min = 10, max = 0 } }

    @ Configuration of every section and group at start-up, and the default value of the SECTION_CONFIGS parameter.
    @ min and max are counts of the 1 Hz Run port, so seconds. The groups are those of OperationalPackets.fppi.
    constant TELEMETRY_SECTION_DEFAULTS = [
        # REALTIME section: downlinked as it is produced
        [
            # Group 0: no packets
            DEFAULT_GROUP_CONFIG,
            # Group 1, health: on change, and at least every 60 s so that a quiet system is told from a dead one
            { sendState = TlmSendState.INHERIT_FROM_PARENT, rates = { rateLogic = RateLogic.ON_CHANGE_MIN_OR_EVERY_MAX, min = 0, max = 60 } },
            # Group 2, operations: on change
            { sendState = TlmSendState.INHERIT_FROM_PARENT, rates = { rateLogic = RateLogic.ON_CHANGE_MIN, min = 0, max = 0 } },
            # Group 3, diagnostics
            DIAGNOSTICS_GROUP_CONFIG,
        ],
        # RECORDED section: stored by tlmLoggerDp as data products, so throttled
        [
            # Group 0: no packets
            DEFAULT_GROUP_CONFIG,
            # Group 1, health: on change at most every 10 s, and at least every 60 s
            { sendState = TlmSendState.INHERIT_FROM_PARENT, rates = { rateLogic = RateLogic.ON_CHANGE_MIN_OR_EVERY_MAX, min = 10, max = 60 } },
            # Group 2, operations: on change at most every 20 s
            { sendState = TlmSendState.INHERIT_FROM_PARENT, rates = { rateLogic = RateLogic.ON_CHANGE_MIN, min = 20, max = 0 } },
            # Group 3, diagnostics
            DIAGNOSTICS_GROUP_CONFIG,
        ]
    ]
}
