// ======================================================================
// \title  DpBurstTestMain.cpp
// \brief  Unit tests of DpBurst
// ======================================================================

#include "DpBurstTester.hpp"
#include "Fw/Test/UnitTest.hpp"

#define BURST_TEST(name, comment)          \
    TEST(DpBurst, name) {                  \
        COMMENT(comment);                  \
        Operational::DpBurstTester tester; \
        tester.test_##name();              \
    }

BURST_TEST(burst, "A burst writes its products in one tick, each with its header, fill and priority")
BURST_TEST(smallest_and_largest, "1 product of 1 byte; 64 products of 65536 bytes; sizes at a record boundary")
BURST_TEST(refused, "A count or size of 0 or above the maximum is refused and writes nothing")
BURST_TEST(busy, "A burst commanded during a burst is refused; the burst in progress goes on")
BURST_TEST(waits_for_buffers, "Without a buffer the burst waits for the next tick and completes")
BURST_TEST(gives_up_without_buffers, "No buffer for MAX_WAIT_TICKS ticks in a row: the burst is given up")
BURST_TEST(waits_in_a_row_only, "Waits that are not in a row do not end the burst")
BURST_TEST(stop, "STOP ends the burst in progress and is accepted when there is none")
BURST_TEST(idle, "Without a burst the tick does nothing")
BURST_TEST(time_tags_differ, "Products written in the same microsecond get different time tags")

int main(int argc, char** argv) {
    ::testing::InitGoogleTest(&argc, argv);
    return RUN_ALL_TESTS();
}
