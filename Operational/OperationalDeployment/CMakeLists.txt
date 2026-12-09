#####
# 'OperationalDeployment' Deployment:
#
# This registers the 'OperationalDeployment' deployment to the build system. 
# Custom components that have not been added at the project-level should be added to 
# the list below.
#
#####

###
# Topology and Components
###

add_fprime_subdirectory("${CMAKE_CURRENT_LIST_DIR}/Top/")

# Add custom components to this specific deployment here
# add_fprime_subdirectory("${CMAKE_CURRENT_LIST_DIR}/MyComponent/")

register_fprime_deployment(
    SOURCES
        "${CMAKE_CURRENT_LIST_DIR}/Main.cpp"
    DEPENDS
        ${FPRIME_CURRENT_MODULE}_Top
)

# Parameter database of the deployment, written beside the binary. It sets rx_dir of the CFDP channels: without it
# CFDP uplink is not confined to the uplink directory.
set(OPERATIONAL_PRM_JSON "${CMAKE_CURRENT_LIST_DIR}/../project/config/PrmDb.json")
set(OPERATIONAL_PRM_DAT "${CMAKE_CURRENT_BINARY_DIR}/PrmDb.dat")
set(OPERATIONAL_DICTIONARY "${CMAKE_CURRENT_BINARY_DIR}/Top/OperationalDeploymentTopologyDictionary.json")
add_custom_command(
    OUTPUT "${OPERATIONAL_PRM_DAT}"
    COMMAND fprime-prm-write dat "${OPERATIONAL_PRM_JSON}" --dictionary "${OPERATIONAL_DICTIONARY}"
            --output "${OPERATIONAL_PRM_DAT}"
    DEPENDS "${OPERATIONAL_PRM_JSON}" "${OPERATIONAL_DICTIONARY}"
    COMMENT "Writing PrmDb.dat from PrmDb.json"
)
add_custom_target(${FPRIME_CURRENT_MODULE}_parameters ALL DEPENDS "${OPERATIONAL_PRM_DAT}")
# The dictionary is an output of the topology module, and the deployment installs PrmDb.dat when it is built
add_dependencies(${FPRIME_CURRENT_MODULE}_parameters ${FPRIME_CURRENT_MODULE}_Top)
add_dependencies(${FPRIME_CURRENT_MODULE} ${FPRIME_CURRENT_MODULE}_parameters)
install(FILES "${OPERATIONAL_PRM_DAT}" DESTINATION "${TOOLCHAIN_NAME}/${FPRIME_CURRENT_MODULE}/bin"
        COMPONENT ${FPRIME_CURRENT_MODULE})
