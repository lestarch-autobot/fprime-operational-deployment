// ======================================================================
// \title  DpBurstTester.cpp
// \brief  Unit tests of DpBurst
// ======================================================================

#include "DpBurstTester.hpp"

namespace Operational {

DpBurstTester::DpBurstTester() : DpBurstGTestBase("DpBurstTester", MAX_HISTORY_SIZE), component("DpBurst") {
    this->initComponents();
    this->connectPorts();
    this->setTestTime(Fw::Time(TimeBase::TB_WORKSTATION_TIME, 100, 999999));
}

Fw::Success::T DpBurstTester::productGet_handler(FwDpIdType id, FwSizeType dataSize, Fw::Buffer& buffer) {
    this->pushProductGetEntry(id, dataSize);
    if (this->m_available == 0) {
        return Fw::Success::FAILURE;
    }
    this->m_available--;
    // dataSize is the size of the whole packet, as the component base requests it
    this->m_buffers.emplace_back(dataSize);
    buffer.set(this->m_buffers.back().data(), dataSize);
    return Fw::Success::SUCCESS;
}

void DpBurstTester::burst(U16 count, U32 size, FwDpPriorityType priority, Fw::CmdResponse response) {
    this->clearHistory();
    this->sendCmd_BURST(0, 11, count, size, priority);
    ASSERT_CMD_RESPONSE_SIZE(1);
    ASSERT_CMD_RESPONSE(0, DpBurst::OPCODE_BURST, 11, response);
    // The command itself writes nothing: products are written on the rate group
    ASSERT_PRODUCT_GET_SIZE(0);
}

void DpBurstTester::tick(U32 buffers) {
    this->m_available = buffers;
    this->invoke_to_run(0, 0);
}

void DpBurstTester::expectProduct(FwSizeType sent,
                                  U32 burst,
                                  U16 index,
                                  U16 count,
                                  U32 size,
                                  FwDpPriorityType priority) {
    ASSERT_LT(sent, this->productSendHistory->size());
    const DpSend& entry = this->productSendHistory->at(sent);
    Fw::DpContainer container(entry.id, entry.buffer);
    ASSERT_EQ(container.deserializeHeader(), Fw::FW_SERIALIZE_OK);
    ASSERT_EQ(container.getPriority(), priority);
    // The buffer requested is filled exactly
    ASSERT_EQ(container.getDataSize(), DpBurst::dataSize(size));
    ASSERT_EQ(entry.buffer.getSize(), Fw::DpContainer::getPacketSizeForDataSize(DpBurst::dataSize(size)));

    Fw::ExternalSerializeBufferWithMemberCopy data(entry.buffer.getData() + Fw::DpContainer::DATA_OFFSET,
                                                   container.getDataSize());
    ASSERT_EQ(data.setBuffLen(container.getDataSize()), Fw::FW_SERIALIZE_OK);
    FwDpIdType id = 0;
    DpBurstHeader header;
    ASSERT_EQ(data.deserializeTo(id), Fw::FW_SERIALIZE_OK);
    ASSERT_EQ(id, this->component.getIdBase() + DpBurst::RecordId::Header);
    ASSERT_EQ(data.deserializeTo(header), Fw::FW_SERIALIZE_OK);
    ASSERT_EQ(header, DpBurstHeader(burst, index, count));
    U32 left = size;
    while (left > 0) {
        const U32 chunk = FW_MIN(left, DpBurst::CHUNK_BYTES);
        FwSizeStoreType length = 0;
        ASSERT_EQ(data.deserializeTo(id), Fw::FW_SERIALIZE_OK);
        ASSERT_EQ(id, this->component.getIdBase() + DpBurst::RecordId::Fill);
        ASSERT_EQ(data.deserializeTo(length), Fw::FW_SERIALIZE_OK);
        ASSERT_EQ(length, chunk);
        U8 bytes[DpBurst::CHUNK_BYTES];
        FwSizeType got = chunk;
        ASSERT_EQ(data.deserializeTo(bytes, got, Fw::Serialization::OMIT_LENGTH), Fw::FW_SERIALIZE_OK);
        for (U32 i = 0; i < chunk; i++) {
            ASSERT_EQ(bytes[i], static_cast<U8>(i));
        }
        left -= chunk;
    }
    ASSERT_EQ(data.getDeserializeSizeLeft(), 0U);
}

void DpBurstTester::test_burst() {
    this->burst(3, 600, 7, Fw::CmdResponse::OK);
    ASSERT_EVENTS_BurstStarted_SIZE(1);
    ASSERT_EVENTS_BurstStarted(0, 1, 3, 600, 7);
    ASSERT_TLM_Bursts(0, 1);
    ASSERT_TLM_Remaining(0, 3);

    this->tick(10);
    ASSERT_PRODUCT_GET_SIZE(3);
    ASSERT_PRODUCT_SEND_SIZE(3);
    for (U16 i = 0; i < 3; i++) {
        ASSERT_PRODUCT_GET(i, this->component.getIdBase() + DpBurst::ContainerId::Burst,
                           Fw::DpContainer::getPacketSizeForDataSize(DpBurst::dataSize(600)));
        this->expectProduct(i, 1, i, 3, 600, 7);
    }
    ASSERT_EVENTS_BurstComplete_SIZE(1);
    ASSERT_EVENTS_BurstComplete(0, 1, 3, 1, 0);
    ASSERT_TLM_ProductsWritten(0, 3);
    ASSERT_TLM_Remaining_SIZE(3);
    ASSERT_TLM_Remaining(2, 0);
    ASSERT_TLM_BufferWaits_SIZE(0);

    // A second burst is numbered 2 and the count of products goes on
    this->burst(1, 1, 0, Fw::CmdResponse::OK);
    ASSERT_EVENTS_BurstStarted(0, 2, 1, 1, 0);
    this->tick(10);
    this->expectProduct(0, 2, 0, 1, 1, 0);
    ASSERT_TLM_ProductsWritten(0, 4);
}

void DpBurstTester::test_smallest_and_largest() {
    this->burst(1, 1, 0xFFFFFFFF, Fw::CmdResponse::OK);
    this->tick(1);
    ASSERT_PRODUCT_SEND_SIZE(1);
    this->expectProduct(0, 1, 0, 1, 1, 0xFFFFFFFF);
    ASSERT_EVENTS_BurstComplete(0, 1, 1, 1, 0);

    this->burst(DpBurst::MAX_COUNT, DpBurst::MAX_SIZE_BYTES, 3, Fw::CmdResponse::OK);
    this->tick(DpBurst::MAX_COUNT);
    ASSERT_PRODUCT_GET_SIZE(DpBurst::MAX_COUNT);
    ASSERT_PRODUCT_SEND_SIZE(DpBurst::MAX_COUNT);
    this->expectProduct(0, 2, 0, DpBurst::MAX_COUNT, DpBurst::MAX_SIZE_BYTES, 3);
    this->expectProduct(DpBurst::MAX_COUNT - 1, 2, DpBurst::MAX_COUNT - 1, DpBurst::MAX_COUNT, DpBurst::MAX_SIZE_BYTES,
                        3);
    ASSERT_EVENTS_BurstComplete(0, 2, DpBurst::MAX_COUNT, 1, 0);
    // One byte under and over a full record
    this->burst(2, DpBurst::CHUNK_BYTES, 3, Fw::CmdResponse::OK);
    this->tick(2);
    this->expectProduct(1, 3, 1, 2, DpBurst::CHUNK_BYTES, 3);
    this->burst(1, DpBurst::CHUNK_BYTES + 1, 3, Fw::CmdResponse::OK);
    this->tick(2);
    this->expectProduct(0, 4, 0, 1, DpBurst::CHUNK_BYTES + 1, 3);
}

void DpBurstTester::test_refused() {
    const struct {
        U16 count;
        U32 size;
        DpBurstRefusal::T reason;
    } cases[] = {
        {0, 100, DpBurstRefusal::COUNT},
        {DpBurst::MAX_COUNT + 1, 100, DpBurstRefusal::COUNT},
        {0xFFFF, 100, DpBurstRefusal::COUNT},
        {1, 0, DpBurstRefusal::SIZE},
        {1, DpBurst::MAX_SIZE_BYTES + 1, DpBurstRefusal::SIZE},
        {1, 0xFFFFFFFF, DpBurstRefusal::SIZE},
    };
    for (const auto& item : cases) {
        this->burst(item.count, item.size, 1, Fw::CmdResponse::VALIDATION_ERROR);
        ASSERT_EVENTS_SIZE(1);
        ASSERT_EVENTS_BurstRefused(0, item.reason);
        ASSERT_TLM_SIZE(0);
        this->tick(10);
        ASSERT_PRODUCT_GET_SIZE(0);
    }
    // A refused burst is not counted
    this->burst(1, 1, 1, Fw::CmdResponse::OK);
    ASSERT_EVENTS_BurstStarted(0, 1, 1, 1, 1);
}

void DpBurstTester::test_busy() {
    this->burst(4, 10, 1, Fw::CmdResponse::OK);
    this->tick(1);
    this->burst(2, 20, 2, Fw::CmdResponse::BUSY);
    ASSERT_EVENTS_SIZE(1);
    ASSERT_EVENTS_BurstRefused(0, DpBurstRefusal::BUSY);
    // The burst in progress goes on as commanded
    this->tick(10);
    ASSERT_PRODUCT_SEND_SIZE(3);
    this->expectProduct(2, 1, 3, 4, 10, 1);
    ASSERT_EVENTS_BurstComplete(0, 1, 4, 2, 1);
}

void DpBurstTester::test_waits_for_buffers() {
    this->burst(5, 100, 1, Fw::CmdResponse::OK);
    this->tick(2);
    ASSERT_PRODUCT_GET_SIZE(3);  // the third request is the one refused
    ASSERT_PRODUCT_SEND_SIZE(2);
    ASSERT_TLM_BufferWaits(0, 1);
    ASSERT_TLM_Remaining(1, 3);
    ASSERT_EVENTS_SIZE(1);  // BurstStarted only
    this->tick(2);
    ASSERT_PRODUCT_SEND_SIZE(4);
    this->tick(2);
    ASSERT_PRODUCT_SEND_SIZE(5);
    for (U16 i = 0; i < 5; i++) {
        this->expectProduct(i, 1, i, 5, 100, 1);
    }
    ASSERT_EVENTS_BurstComplete_SIZE(1);
    ASSERT_EVENTS_BurstComplete(0, 1, 5, 3, 2);
    ASSERT_TLM_BufferWaits_SIZE(2);
    ASSERT_TLM_BufferWaits(1, 2);
}

void DpBurstTester::test_gives_up_without_buffers() {
    this->burst(3, 100, 1, Fw::CmdResponse::OK);
    this->tick(1);
    for (U32 i = 0; i < DpBurst::MAX_WAIT_TICKS; i++) {
        ASSERT_EVENTS_BurstAborted_SIZE(0);
        this->tick(0);
    }
    ASSERT_EVENTS_BurstAborted_SIZE(1);
    ASSERT_EVENTS_BurstAborted(0, 1, 1, 3);
    ASSERT_EVENTS_BurstComplete_SIZE(0);
    ASSERT_PRODUCT_SEND_SIZE(1);
    ASSERT_TLM_Remaining(this->tlmHistory_Remaining->size() - 1, 0);

    // Given up: no more requests, and the next burst is accepted
    this->clearHistory();
    this->tick(10);
    ASSERT_PRODUCT_GET_SIZE(0);
    this->burst(1, 1, 1, Fw::CmdResponse::OK);
    this->tick(10);
    this->expectProduct(0, 2, 0, 1, 1, 1);
    ASSERT_TLM_BufferWaits_SIZE(0);
}

void DpBurstTester::test_waits_in_a_row_only() {
    this->burst(DpBurst::MAX_COUNT, 10, 1, Fw::CmdResponse::OK);
    // A buffer now and then: the burst is slow, and is not given up
    for (U32 i = 0; i < 3 * DpBurst::MAX_WAIT_TICKS; i++) {
        this->tick((i % (DpBurst::MAX_WAIT_TICKS - 1)) == 0 ? 1 : 0);
    }
    ASSERT_EVENTS_BurstAborted_SIZE(0);
    ASSERT_PRODUCT_SEND_SIZE(4);
    this->tick(DpBurst::MAX_COUNT);
    ASSERT_EVENTS_BurstComplete_SIZE(1);
}

void DpBurstTester::test_stop() {
    // Nothing in progress: accepted, no event
    this->sendCmd_STOP(0, 5);
    ASSERT_CMD_RESPONSE(0, DpBurst::OPCODE_STOP, 5, Fw::CmdResponse::OK);
    ASSERT_EVENTS_SIZE(0);

    this->burst(4, 10, 1, Fw::CmdResponse::OK);
    this->tick(1);
    this->clearHistory();
    this->sendCmd_STOP(0, 6);
    ASSERT_CMD_RESPONSE(0, DpBurst::OPCODE_STOP, 6, Fw::CmdResponse::OK);
    ASSERT_EVENTS_BurstStopped_SIZE(1);
    ASSERT_EVENTS_BurstStopped(0, 1, 1, 4);
    ASSERT_TLM_Remaining(0, 0);
    this->tick(10);
    ASSERT_PRODUCT_GET_SIZE(0);
    ASSERT_EVENTS_BurstComplete_SIZE(0);
}

void DpBurstTester::test_idle() {
    for (U32 i = 0; i < 5; i++) {
        this->tick(10);
    }
    ASSERT_PRODUCT_GET_SIZE(0);
    ASSERT_EVENTS_SIZE(0);
    ASSERT_TLM_SIZE(0);
}

void DpBurstTester::test_time_tags_differ() {
    // The clock stands still, at the last microsecond of a second: each tag is still after the one before
    this->burst(3, 10, 1, Fw::CmdResponse::OK);
    this->tick(10);
    this->burst(1, 10, 1, Fw::CmdResponse::OK);
    this->tick(10);
    ASSERT_PRODUCT_SEND_SIZE(1);
    Fw::DpContainer last(this->productSendHistory->at(0).id, this->productSendHistory->at(0).buffer);
    ASSERT_EQ(last.deserializeHeader(), Fw::FW_SERIALIZE_OK);
    ASSERT_EQ(last.getTimeTag(), Fw::Time(TimeBase::TB_WORKSTATION_TIME, 101, 2));

    // The clock moves on: the tag is the time
    this->setTestTime(Fw::Time(TimeBase::TB_WORKSTATION_TIME, 200, 5));
    this->burst(2, 10, 1, Fw::CmdResponse::OK);
    this->tick(10);
    Fw::DpContainer first(this->productSendHistory->at(0).id, this->productSendHistory->at(0).buffer);
    Fw::DpContainer second(this->productSendHistory->at(1).id, this->productSendHistory->at(1).buffer);
    ASSERT_EQ(first.deserializeHeader(), Fw::FW_SERIALIZE_OK);
    ASSERT_EQ(second.deserializeHeader(), Fw::FW_SERIALIZE_OK);
    ASSERT_EQ(first.getTimeTag(), Fw::Time(TimeBase::TB_WORKSTATION_TIME, 200, 5));
    ASSERT_EQ(second.getTimeTag(), Fw::Time(TimeBase::TB_WORKSTATION_TIME, 200, 6));
}

}  // namespace Operational
