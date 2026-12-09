####
# This sets up the build system for the 'Operational' project, including
# components and deployments from project.cmake. In addition, it imports the core F Prime components.
####

cmake_minimum_required(VERSION 3.24.2)
project(FprimeOperationalDeployment C CXX)

###
# F' Core Setup
# This includes all of the F prime core components, and imports the make-system.
###
include("${CMAKE_CURRENT_LIST_DIR}/lib/fprime/cmake/FPrime.cmake")
# NOTE: register custom targets between these two lines
fprime_setup_included_code()


# RpiCamera: sizes the buffers of the standard DataProducts subtopology for JPEG images.
# A configuration override, so it is registered before the modules that use it.
add_fprime_subdirectory("${CMAKE_CURRENT_LIST_DIR}/lib/fprime-sensors/fprime-sensors/RpiCamera/Subtopology/DataProductsConfig")

# This includes project-wide objects
add_fprime_subdirectory("${CMAKE_CURRENT_LIST_DIR}/Operational")
