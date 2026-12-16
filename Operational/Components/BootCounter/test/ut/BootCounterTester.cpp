// ======================================================================
// \title  BootCounterTester.cpp
// \brief  Test harness of BootCounter
// ======================================================================

#include "BootCounterTester.hpp"
#include "Os/File.hpp"
#include "Os/FileSystem.hpp"

namespace Operational {

static const char* const FILE_NAME = "bootCount.ut.dat";

BootCounterTester::BootCounterTester() : BootCounterGTestBase("Tester", MAX_HISTORY_SIZE), component("BootCounter") {
    this->initComponents();
    this->connectPorts();
    (void)Os::FileSystem::removeFile(FILE_NAME);
}

BootCounterTester::~BootCounterTester() {
    (void)Os::FileSystem::removeFile(FILE_NAME);
}

void BootCounterTester::startAndExpect(const char* fileName, U32 count, BootCountStatus status) {
    this->component.configure(Fw::String(fileName));
    ASSERT_EQ(this->component.getCount(), count);
    this->invoke_to_run(0, 0);
    this->invoke_to_run(0, 0);
    ASSERT_EVENTS_SIZE(1);
    if ((status == BootCountStatus::OK) || (status == BootCountStatus::NEW_FILE)) {
        ASSERT_EVENTS_BootCounted(0, count, status);
    } else {
        ASSERT_EVENTS_BootCountNotStored(0, count, status);
    }
    ASSERT_TLM_BootCount_SIZE(2);
    ASSERT_TLM_BootCount(1, count);
    ASSERT_TLM_Status(1, status);
}

void BootCounterTester::writeFile(const U8* bytes, FwSizeType size) {
    Os::File file;
    ASSERT_EQ(file.open(FILE_NAME, Os::File::OPEN_CREATE, Os::File::OVERWRITE), Os::File::OP_OK);
    ASSERT_EQ(file.write(bytes, size, Os::File::WAIT), Os::File::OP_OK);
    file.close();
}

void BootCounterTester::test_new_file() {
    this->startAndExpect(FILE_NAME, 1, BootCountStatus::NEW_FILE);
    FwSizeType size = 0;
    ASSERT_EQ(Os::FileSystem::getFileSize(FILE_NAME, size), Os::FileSystem::OP_OK);
    ASSERT_EQ(size, static_cast<FwSizeType>(BootCounter::FILE_SIZE));
}

void BootCounterTester::test_counts_each_start() {
    for (U32 start = 1; start <= 5; start++) {
        BootCounter other("Other");
        other.configure(Fw::String(FILE_NAME));
        ASSERT_EQ(other.getCount(), start);
    }
    this->startAndExpect(FILE_NAME, 6, BootCountStatus::OK);
}

void BootCounterTester::test_invalid_file() {
    const U8 bytes[BootCounter::FILE_SIZE] = {0, 0, 0, 9, 0, 0, 0, 9};
    writeFile(bytes, sizeof bytes);
    this->startAndExpect(FILE_NAME, 1, BootCountStatus::INVALID_FILE);
    // The file is repaired: the next start counts on
    BootCounter other("Other");
    other.configure(Fw::String(FILE_NAME));
    ASSERT_EQ(other.getCount(), 2U);
    ASSERT_EQ(other.m_status, BootCountStatus::OK);
}

void BootCounterTester::test_short_file() {
    const U8 bytes[3] = {0, 0, 1};
    writeFile(bytes, sizeof bytes);
    this->startAndExpect(FILE_NAME, 1, BootCountStatus::INVALID_FILE);
}

void BootCounterTester::test_store_failed() {
    this->startAndExpect("no-such-directory/bootCount.dat", 1, BootCountStatus::STORE_FAILED);
}

void BootCounterTester::test_wraps_to_one() {
    const U8 bytes[BootCounter::FILE_SIZE] = {0xFF, 0xFF, 0xFF, 0xFF, 0, 0, 0, 0};
    writeFile(bytes, sizeof bytes);
    this->startAndExpect(FILE_NAME, 1, BootCountStatus::OK);
}

void BootCounterTester::test_file_untouched_after_start() {
    this->startAndExpect(FILE_NAME, 1, BootCountStatus::NEW_FILE);
    ASSERT_EQ(Os::FileSystem::removeFile(FILE_NAME), Os::FileSystem::OP_OK);
    for (U32 i = 0; i < 5; i++) {
        this->invoke_to_run(0, 0);
    }
    ASSERT_FALSE(Os::FileSystem::exists(FILE_NAME));
    ASSERT_TLM_BootCount(6, 1);
    ASSERT_EVENTS_SIZE(1);
}

void BootCounterTester::test_not_configured() {
    this->invoke_to_run(0, 0);
    ASSERT_EVENTS_BootCountNotStored_SIZE(1);
    ASSERT_EVENTS_BootCountNotStored(0, 0, BootCountStatus::NOT_COUNTED);
    ASSERT_TLM_BootCount(0, 0);
}

}  // namespace Operational
