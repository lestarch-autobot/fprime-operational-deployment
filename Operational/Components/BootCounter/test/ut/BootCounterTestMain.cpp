// ======================================================================
// \title  BootCounterTestMain.cpp
// \brief  Unit tests of BootCounter
// ======================================================================

#include "BootCounterTester.hpp"
#include "Fw/Test/UnitTest.hpp"

#define BOOT_TEST(name, comment)               \
    TEST(BootCounter, name) {                  \
        COMMENT(comment);                      \
        Operational::BootCounterTester tester; \
        tester.test_##name();                  \
    }

BOOT_TEST(new_file, "No file: the count is 1 and the file is written")
BOOT_TEST(counts_each_start, "Each start on the same file counts one more")
BOOT_TEST(invalid_file, "A file failing its check: count 1, warning, file repaired")
BOOT_TEST(short_file, "A truncated file: count 1, warning")
BOOT_TEST(long_file, "A file longer than 8 bytes: count 1, warning")
BOOT_TEST(read_failed, "A file that cannot be read: count 0, warning, file left as it is")
BOOT_TEST(store_failed_keeps_file, "A valid file and a blocked store: count N + 1 with a warning, file still N")
BOOT_TEST(store_failed, "The file cannot be written: warning, count still reported")
BOOT_TEST(wraps_to_one, "The maximum count wraps to 1, not 0")
BOOT_TEST(file_untouched_after_start, "The file is not read or written after start-up")
BOOT_TEST(not_configured, "Without configure the count is 0 and a warning is sent")

int main(int argc, char** argv) {
    ::testing::InitGoogleTest(&argc, argv);
    return RUN_ALL_TESTS();
}
