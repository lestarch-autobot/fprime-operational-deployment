register_fprime_module(
    AUTOCODER_INPUTS
        "${CMAKE_CURRENT_LIST_DIR}/BootCounter.fpp"
    SOURCES
        "${CMAKE_CURRENT_LIST_DIR}/BootCounter.cpp"
    DEPENDS
        Os
)

### UTs ###
register_fprime_ut(
    AUTOCODER_INPUTS
        "${CMAKE_CURRENT_LIST_DIR}/BootCounter.fpp"
    SOURCES
        "${CMAKE_CURRENT_LIST_DIR}/test/ut/BootCounterTestMain.cpp"
        "${CMAKE_CURRENT_LIST_DIR}/test/ut/BootCounterTester.cpp"
    UT_AUTO_HELPERS
)
