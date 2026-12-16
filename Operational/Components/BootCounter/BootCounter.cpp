// ======================================================================
// \title  BootCounter.cpp
// \brief  Counts the starts of the software in a file read and written once, at start-up
// ======================================================================

#include "Operational/Components/BootCounter/BootCounter.hpp"
#include <limits>
#include "Os/File.hpp"
#include "Os/FileSystem.hpp"

namespace Operational {

BootCounter::BootCounter(const char* const compName) : BootCounterComponentBase(compName) {}

BootCounter::~BootCounter() {}

void BootCounter::configure(const Fw::ConstStringBase& fileName) {
    FW_ASSERT(this->m_status == BootCountStatus::NOT_COUNTED, static_cast<FwAssertArgType>(this->m_status.e));
    U32 stored = 0;
    BootCountStatus status = BootCountStatus::OK;
    if (not readCount(fileName, stored, status)) {
        stored = 0;
    }
    if (status == BootCountStatus::READ_FAILED) {
        // The file may hold a good count: it is left as it is, and the count of this start is not known
        this->m_count = 0;
    } else {
        // The count wraps past its maximum to 1, never to the "not known" value 0
        this->m_count = (stored == std::numeric_limits<U32>::max()) ? 1 : (stored + 1);
        if (not storeCount(fileName, this->m_count)) {
            status = BootCountStatus::STORE_FAILED;
        }
    }
    this->m_status = status;
}

U32 BootCounter::getCount() const {
    return this->m_count;
}

void BootCounter::run_handler(FwIndexType portNum, U32 context) {
    if (not this->m_reported) {
        this->m_reported = true;
        this->m_startTime = this->getTime().getSeconds();
        if ((this->m_status == BootCountStatus::OK) || (this->m_status == BootCountStatus::NEW_FILE)) {
            this->log_ACTIVITY_HI_BootCounted(this->m_count, this->m_status);
        } else {
            this->log_WARNING_HI_BootCountNotStored(this->m_count, this->m_status);
        }
    }
    this->tlmWrite_BootCount(this->m_count);
    this->tlmWrite_Status(this->m_status);
    this->tlmWrite_StartTime(this->m_startTime);
}

bool BootCounter::readCount(const Fw::ConstStringBase& fileName, U32& count, BootCountStatus& status) {
    Os::File file;
    Os::File::Status fileStatus = file.open(fileName.toChar(), Os::File::OPEN_READ);
    if (fileStatus != Os::File::OP_OK) {
        status = (fileStatus == Os::File::DOESNT_EXIST) ? BootCountStatus::NEW_FILE : BootCountStatus::READ_FAILED;
        return false;
    }
    // One byte more than the file holds is asked for, so that a longer file is seen
    U8 bytes[FILE_SIZE + 1] = {};
    FwSizeType size = sizeof bytes;
    fileStatus = file.read(bytes, size, Os::File::WAIT);
    file.close();
    if (fileStatus != Os::File::OP_OK) {
        status = BootCountStatus::READ_FAILED;
        return false;
    }
    U32 value = 0;
    U32 check = 0;
    for (FwSizeType i = 0; i < sizeof(U32); i++) {
        value = (value << 8) | bytes[i];
        check = (check << 8) | bytes[sizeof(U32) + i];
    }
    if ((size != FILE_SIZE) || (check != ~value)) {
        status = BootCountStatus::INVALID_FILE;
        return false;
    }
    count = value;
    status = BootCountStatus::OK;
    return true;
}

bool BootCounter::storeCount(const Fw::ConstStringBase& fileName, U32 count) {
    Fw::FileNameString temporary;
    if (temporary.format("%s.tmp", fileName.toChar()) != Fw::FormatStatus::SUCCESS) {
        return false;
    }
    U8 bytes[FILE_SIZE];
    const U32 check = ~count;
    for (FwSizeType i = 0; i < sizeof(U32); i++) {
        const U32 shift = static_cast<U32>(8 * (sizeof(U32) - 1 - i));
        bytes[i] = static_cast<U8>(count >> shift);
        bytes[sizeof(U32) + i] = static_cast<U8>(check >> shift);
    }
    Os::File file;
    if (file.open(temporary.toChar(), Os::File::OPEN_CREATE, Os::File::OVERWRITE) != Os::File::OP_OK) {
        return false;
    }
    FwSizeType size = FILE_SIZE;
    Os::File::Status fileStatus = file.write(bytes, size, Os::File::WAIT);
    if (fileStatus == Os::File::OP_OK) {
        fileStatus = file.flush();
    }
    file.close();
    if ((fileStatus == Os::File::OP_OK) && (size == FILE_SIZE) &&
        (Os::FileSystem::moveFile(temporary.toChar(), fileName.toChar()) == Os::FileSystem::OP_OK)) {
        return true;
    }
    // Best effort: the failure is already reported, and a temporary file left behind is overwritten next start
    (void)Os::FileSystem::removeFile(temporary.toChar());
    return false;
}

}  // namespace Operational
