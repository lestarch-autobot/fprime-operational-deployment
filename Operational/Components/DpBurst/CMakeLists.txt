register_fprime_module(
    AUTOCODER_INPUTS
        "${CMAKE_CURRENT_LIST_DIR}/DpBurst.fpp"
    SOURCES
        "${CMAKE_CURRENT_LIST_DIR}/DpBurst.cpp"
)

### UTs ###
register_fprime_ut(
    AUTOCODER_INPUTS
        "${CMAKE_CURRENT_LIST_DIR}/DpBurst.fpp"
    SOURCES
        "${CMAKE_CURRENT_LIST_DIR}/test/ut/DpBurstTestMain.cpp"
        "${CMAKE_CURRENT_LIST_DIR}/test/ut/DpBurstTester.cpp"
    UT_AUTO_HELPERS
)
