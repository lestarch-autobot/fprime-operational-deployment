####
# Operational/project/config/CMakeLists.txt:
#
# Configuration overrides for F Prime subtopologies and components.
# ComCcsdsConfig: communication buffer counts sized for CFDP downlink of camera data products.
# CommandDispatcherImplCfg: opcode table sized for the commands of this deployment.
# AcConstants: ActiveRateGroupOutputPorts raised to 16 (copy of lib/fprime/default/config at the submodule revision).
# FpConstants: FW_CMD_STRING_MAX_SIZE sized for file paths (copy of lib/fprime/default/config at the submodule revision).
# CdhCoreTlmConfig: CdhCore.tlmSend is Svc.TlmPacketizer instead of Svc.TlmChan.
# DataProductsConfig: buffers sized for an image, and queues and buffer count for a burst of 10 products.
# DpCatalogCfg: DP_MAX_FILES raised from 127 to 4096 for three days of products.
# WasmSequencerCfg: DEFAULT_SEQ_BASE_DIR is "." so that sequence files are confined to the working directory (copy of lib/fprime/default/config at the submodule revision).
# TlmPacketizerCfg: rates of the telemetry groups in the realtime and recorded sections.
# TlmPacketizerCfg.hpp: MAX_PACKETIZER_CHANNELS raised from 200 to 256 for the channels of the second scheduler and sequencer.
####
register_fprime_config(
    CONFIGURATION_OVERRIDES
        "${CMAKE_CURRENT_LIST_DIR}/CdhCoreTlmConfig.fpp"
        "${CMAKE_CURRENT_LIST_DIR}/ComCcsdsConfig.fpp"
        "${CMAKE_CURRENT_LIST_DIR}/CommandDispatcherImplCfg.hpp"
        "${CMAKE_CURRENT_LIST_DIR}/DataProductsConfig.fpp"
        "${CMAKE_CURRENT_LIST_DIR}/DpCatalogCfg.hpp"
        "${CMAKE_CURRENT_LIST_DIR}/AcConstants.fpp"
        "${CMAKE_CURRENT_LIST_DIR}/FpConstants.fpp"
        "${CMAKE_CURRENT_LIST_DIR}/WasmSequencerCfg.fpp"
        "${CMAKE_CURRENT_LIST_DIR}/TlmPacketizerCfg.fpp"
        "${CMAKE_CURRENT_LIST_DIR}/TlmPacketizerCfg.hpp"
    INTERFACE
)
