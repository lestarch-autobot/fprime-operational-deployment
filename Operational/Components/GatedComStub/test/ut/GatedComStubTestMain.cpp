// ======================================================================
// \title  GatedComStubTestMain.cpp
// \brief  Unit tests of GatedComStub
// ======================================================================

#include "Fw/Test/UnitTest.hpp"
#include "GatedComStubTester.hpp"
#include "STest/Random/Random.hpp"

#define GATED_TEST(name, comment)                 \
    TEST(GatedComStub, name) {                    \
        COMMENT(comment);                         \
        Operational::GatedComStubTester tester;   \
        tester.test_##name();                     \
    }

GATED_TEST(start_closed, "Closed by default: no status until the link is opened")
GATED_TEST(start_open, "START_LINK open: SUCCESS when the driver connects")
GATED_TEST(send_and_receive, "Frames go to the driver; the uplink passes in both states")
GATED_TEST(refuse_while_closed, "Closed: frame refused with FAILURE; opened: one SUCCESS")
GATED_TEST(open_without_failure, "Opening reports no SUCCESS when no failure was reported")
GATED_TEST(open_before_driver, "Opened before the driver connects: SUCCESS at the connection")
GATED_TEST(driver_failure, "A driver failure is recovered by the driver, not by the link command")
GATED_TEST(driver_retry, "SEND_RETRY is retried up to the limit")
GATED_TEST(driver_failure_while_closed, "A driver lost while closed is found at the first send")
GATED_TEST(random, "Random commands, connections and frames never report an unexpected status")

int main(int argc, char** argv) {
    ::testing::InitGoogleTest(&argc, argv);
    STest::Random::seed();
    return RUN_ALL_TESTS();
}
