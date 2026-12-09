####
# Operational/project/config/CMakeLists.txt:
#
# Configuration overrides for F Prime subtopologies and components.
# ComCcsdsConfig: communication buffer counts sized for CFDP downlink of camera data products.
####
register_fprime_config(
    CONFIGURATION_OVERRIDES
        "${CMAKE_CURRENT_LIST_DIR}/ComCcsdsConfig.fpp"
    INTERFACE
)
