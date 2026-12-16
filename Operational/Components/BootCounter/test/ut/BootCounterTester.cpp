// ======================================================================
// \title  BootCounterTester.cpp
// \brief  Test harness of BootCounter
// ======================================================================

#include "BootCounterTester.hpp"
#include "Os/File.hpp"
#include "Os/FileSystem.hpp"

namespace Operational {

static const char* const FILE_NAME = "bootCount.ut.dat";
static const char* const TEMPORARY_NAME = "bootCount.ut.dat.tmp";
static const U32 START_S = 1000;

BootCounterTester::BootCounterTester() : BootCounterGTestBase("Tester", MAX_HISTORY_SIZE), component("BootCounter") {
    this->initComponents();
    this->connectPorts();
    cleanFiles();
}

BootCounterTester::~BootCounterTester() {
    cleanFiles();
}

void BootCounterTester::cleanFiles() {
    (void)Os::FileSystem::removeFile(FILE_NAME);
    (void)Os::FileSystem::removeFile(TEMPORARY_NAME);
    (void)Os::FileSystem::removeDirectory(FILE_NAME);
    (void)Os::FileSystem::removeDirectory(TEMPORARY_NAME);
}

void BootCounterTester::startAndExpect(const char* fileName, U32 count, BootCountStatus status) {
    this->component.configure(Fw::String(fileName));
    ASSERT_EQ(this->component.getCount(), count);
    this->setTestTime(Fw::Time(TimeBase::TB_WORKSTATION_TIME, START_S, 0));
    this->invoke_to_run(0, 0);
    this->setTestTime(Fw::Time(TimeBase::TB_WORKSTATION_TIME, START_S + 4, 0));
    this->invoke_to_run(0, 0);
    ASSERT_EVENTS_SIZE(1);
    if ((status == BootCountStatus::OK) || (status == BootCountStatus::NEW_FILE)) {
        ASSERT_EVENTS_BootCounted(0, count, status);
    } else {
        ASSERT_EVENTS_BootCountNotStored(0, count, status);
    }
    ASSERT_TLM_BootCount_SIZE(2);
    ASSERT_TLM_BootCount(1, count);
    ASSERT_TLM_Status_SIZE(2);
    ASSERT_TLM_Status(1, status);
    // The time of the first run, not of the latest
    ASSERT_TLM_StartTime_SIZE(2);
    ASSERT_TLM_StartTime(1, START_S);
}

void BootCounterTester::expectFile(U32 count) {
    U8 bytes[BootCounter::FILE_SIZE + 1] = {};
    FwSizeType size = sizeof bytes;
    Os::File file;
    ASSERT_EQ(file.open(FILE_NAME, Os::File::OPEN_READ), Os::File::OP_OK);
    ASSERT_EQ(file.read(bytes, size, Os::File::WAIT), Os::File::OP_OK);
    file.close();
    ASSERT_EQ(size, static_cast<FwSizeType>(BootCounter::FILE_SIZE));
    for (U32 i = 0; i < 4; i++) {
        const U8 byte = static_cast<U8>(count >> (8 * (3 - i)));
        ASSERT_EQ(bytes[i], byte);
        ASSERT_EQ(bytes[4 + i], static_cast<U8>(~byte));
    }
}

void BootCounterTester::writeFile(const U8* bytes, FwSizeType size) {
    Os::File file;
    ASSERT_EQ(file.open(FILE_NAME, Os::File::OPEN_CREATE, Os::File::OVERWRITE), Os::File::OP_OK);
    ASSERT_EQ(file.write(bytes, size, Os::File::WAIT), Os::File::OP_OK);
    file.close();
}

void BootCounterTester::test_new_file() {
    this->startAndExpect(FILE_NAME, 1, BootCountStatus::NEW_FILE);
    expectFile(1);
}

void BootCounterTester::test_counts_each_start() {
    for (U32 start = 1; start <= 5; start++) {
        BootCounter other("Other");
        other.configure(Fw::String(FILE_NAME));
        ASSERT_EQ(other.getCount(), start);
    }
    this->startAndExpect(FILE_NAME, 6, BootCountStatus::OK);
    expectFile(6);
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

void BootCounterTester::test_long_file() {
    const U8 bytes[BootCounter::FILE_SIZE + 4] = {0, 0, 0, 9, 0xFF, 0xFF, 0xFF, 0xF6, 0, 0, 0, 0};
    writeFile(bytes, sizeof bytes);
    this->startAndExpect(FILE_NAME, 1, BootCountStatus::INVALID_FILE);
}

void BootCounterTester::test_read_failed() {
    // A directory in place of the file exists and cannot be read as a file
    ASSERT_EQ(Os::FileSystem::createDirectory(FILE_NAME), Os::FileSystem::OP_OK);
    this->startAndExpect(FILE_NAME, 0, BootCountStatus::READ_FAILED);
    // Nothing was written in its place
    ASSERT_EQ(Os::FileSystem::removeDirectory(FILE_NAME), Os::FileSystem::OP_OK);
    ASSERT_FALSE(Os::FileSystem::exists(TEMPORARY_NAME));
}

void BootCounterTester::test_store_failed() {
    this->startAndExpect("no-such-directory/bootCount.dat", 1, BootCountStatus::STORE_FAILED);
}

void BootCounterTester::test_store_failed_keeps_file() {
    const U8 bytes[BootCounter::FILE_SIZE] = {0, 0, 0, 41, 0xFF, 0xFF, 0xFF, 0xD6};
    writeFile(bytes, sizeof bytes);
    // A directory in place of the temporary file blocks the store
    ASSERT_EQ(Os::FileSystem::createDirectory(TEMPORARY_NAME), Os::FileSystem::OP_OK);
    this->startAndExpect(FILE_NAME, 42, BootCountStatus::STORE_FAILED);
    expectFile(41);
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
    // Nor is it read: another count put in the file does not change the count reported
    const U8 bytes[BootCounter::FILE_SIZE] = {0, 0, 0, 41, 0xFF, 0xFF, 0xFF, 0xD6};
    writeFile(bytes, sizeof bytes);
    this->invoke_to_run(0, 0);
    ASSERT_TLM_BootCount(7, 1);
    expectFile(41);
    ASSERT_EVENTS_SIZE(1);
}

void BootCounterTester::test_not_configured() {
    this->invoke_to_run(0, 0);
    ASSERT_EVENTS_BootCountNotStored_SIZE(1);
    ASSERT_EVENTS_BootCountNotStored(0, 0, BootCountStatus::NOT_COUNTED);
    ASSERT_TLM_BootCount(0, 0);
}

}  // namespace Operational
