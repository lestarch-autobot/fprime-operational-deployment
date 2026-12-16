register_fprime_module(
    AUTOCODER_INPUTS
        "${CMAKE_CURRENT_LIST_DIR}/GatedComStub.fpp"
    SOURCES
        "${CMAKE_CURRENT_LIST_DIR}/GatedComStub.cpp"
    DEPENDS
        Fw_Logger
)

### UTs ###
register_fprime_ut(
    AUTOCODER_INPUTS
        "${CMAKE_CURRENT_LIST_DIR}/GatedComStub.fpp"
    SOURCES
        "${CMAKE_CURRENT_LIST_DIR}/test/ut/GatedComStubTestMain.cpp"
        "${CMAKE_CURRENT_LIST_DIR}/test/ut/GatedComStubTester.cpp"
    DEPENDS
        STest
    UT_AUTO_HELPERS
)
