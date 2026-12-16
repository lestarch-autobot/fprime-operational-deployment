// ======================================================================
// \title  DpBurst.cpp
// \brief  Test source of data products in bursts
// ======================================================================

#include "Operational/Components/DpBurst/DpBurst.hpp"

namespace Operational {

DpBurst::DpBurst(const char* const compName) : DpBurstComponentBase(compName) {
    for (U32 i = 0; i < CHUNK_BYTES; i++) {
        this->m_fill[i] = static_cast<U8>(i);
    }
}

FwSizeType DpBurst::dataSize(U32 size) {
    FW_ASSERT(size <= MAX_SIZE_BYTES, static_cast<FwAssertArgType>(size));
    const FwSizeType chunks = (static_cast<FwSizeType>(size) + CHUNK_BYTES - 1) / CHUNK_BYTES;
    return DpBurstHeader::SERIALIZED_SIZE + sizeof(FwDpIdType) + size +
           chunks * (sizeof(FwDpIdType) + sizeof(FwSizeStoreType));
}

Fw::Time DpBurst::nextTimeTag() {
    Fw::Time tag = this->getTime();
    if (this->m_tagged && (tag.getTimeBase() == this->m_lastTag.getTimeBase()) && (tag <= this->m_lastTag)) {
        tag = Fw::Time::add(this->m_lastTag, Fw::Time(tag.getTimeBase(), 0, 0, 1));
    }
    this->m_lastTag = tag;
    this->m_tagged = true;
    return tag;
}

void DpBurst::writeProduct(DpContainer& container) {
    const DpBurstHeader header(this->m_burst, static_cast<U16>(this->m_count - this->m_remaining), this->m_count);
    Fw::SerializeStatus status = container.serializeRecord_Header(header);
    FW_ASSERT(status == Fw::FW_SERIALIZE_OK, static_cast<FwAssertArgType>(status));
    // Bounded: m_size is at most MAX_SIZE_BYTES, so at most MAX_SIZE_BYTES / CHUNK_BYTES records
    for (U32 left = this->m_size; left > 0;) {
        const U32 chunk = FW_MIN(left, CHUNK_BYTES);
        status = container.serializeRecord_Fill(this->m_fill, chunk);
        FW_ASSERT(status == Fw::FW_SERIALIZE_OK, static_cast<FwAssertArgType>(status));
        left -= chunk;
    }
    container.setPriority(this->m_priority);
    this->dpSend(container, this->nextTimeTag());
    this->m_remaining--;
    this->m_written++;
}

void DpBurst::endBurst() {
    this->m_remaining = 0;
    this->m_waitTicks = 0;
    this->tlmWrite_Remaining(0);
}

void DpBurst::run_handler(FwIndexType portNum, U32 context) {
    if (this->m_remaining == 0) {
        return;
    }
    this->m_ticks++;
    const FwSizeType size = dataSize(this->m_size);
    bool waited = false;
    const U16 before = this->m_remaining;
    // Bounded: m_remaining is at most MAX_COUNT and falls on every pass that does not leave the loop
    while (this->m_remaining > 0) {
        DpContainer container;
        if (this->dpGet_Burst(size, container) != Fw::Success::SUCCESS) {
            waited = true;
            break;
        }
        this->writeProduct(container);
    }
    if (waited) {
        this->m_bufferWaits++;
        this->m_burstWaits++;
        this->tlmWrite_BufferWaits(this->m_bufferWaits);
    }
    // A tick that wrote a product is not one of the ticks in a row without a buffer
    this->m_waitTicks = (this->m_remaining < before) ? 0 : (this->m_waitTicks + 1);
    this->tlmWrite_ProductsWritten(this->m_written);
    this->tlmWrite_Remaining(this->m_remaining);
    if (this->m_remaining == 0) {
        this->log_ACTIVITY_HI_BurstComplete(this->m_burst, this->m_count, this->m_ticks, this->m_burstWaits);
        this->endBurst();
    } else if (this->m_waitTicks >= MAX_WAIT_TICKS) {
        this->log_WARNING_HI_BurstAborted(this->m_burst, static_cast<U16>(this->m_count - this->m_remaining),
                                          this->m_count);
        this->endBurst();
    }
}

void DpBurst::BURST_cmdHandler(FwOpcodeType opCode, U32 cmdSeq, U16 count, U32 size, FwDpPriorityType priority) {
    if (this->m_remaining > 0) {
        this->log_WARNING_LO_BurstRefused(DpBurstRefusal::BUSY);
        this->cmdResponse_out(opCode, cmdSeq, Fw::CmdResponse::BUSY);
        return;
    }
    if ((count == 0) || (count > MAX_COUNT)) {
        this->log_WARNING_LO_BurstRefused(DpBurstRefusal::COUNT);
        this->cmdResponse_out(opCode, cmdSeq, Fw::CmdResponse::VALIDATION_ERROR);
        return;
    }
    if ((size == 0) || (size > MAX_SIZE_BYTES)) {
        this->log_WARNING_LO_BurstRefused(DpBurstRefusal::SIZE);
        this->cmdResponse_out(opCode, cmdSeq, Fw::CmdResponse::VALIDATION_ERROR);
        return;
    }
    this->m_burst++;
    this->m_count = count;
    this->m_remaining = count;
    this->m_size = size;
    this->m_priority = priority;
    this->m_ticks = 0;
    this->m_burstWaits = 0;
    this->m_waitTicks = 0;
    this->tlmWrite_Bursts(this->m_burst);
    this->tlmWrite_Remaining(this->m_remaining);
    this->log_ACTIVITY_HI_BurstStarted(this->m_burst, count, size, priority);
    this->cmdResponse_out(opCode, cmdSeq, Fw::CmdResponse::OK);
}

void DpBurst::STOP_cmdHandler(FwOpcodeType opCode, U32 cmdSeq) {
    if (this->m_remaining > 0) {
        this->log_ACTIVITY_HI_BurstStopped(this->m_burst, static_cast<U16>(this->m_count - this->m_remaining),
                                           this->m_count);
        this->endBurst();
    }
    this->cmdResponse_out(opCode, cmdSeq, Fw::CmdResponse::OK);
}

}  // namespace Operational
