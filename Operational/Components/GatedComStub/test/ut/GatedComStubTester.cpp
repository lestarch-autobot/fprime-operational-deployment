// ======================================================================
// \title  GatedComStubTester.cpp
// \brief  Test harness of GatedComStub
// ======================================================================

#include "GatedComStubTester.hpp"
#include <STest/Pick/Pick.hpp>

namespace Operational {

GatedComStubTester ::GatedComStubTester()
    : GatedComStubGTestBase("Tester", MAX_HISTORY_SIZE), component("GatedComStub") {
    this->initComponents();
    this->connectPorts();
}

// ----------------------------------------------------------------------
// Helpers
// ----------------------------------------------------------------------

Drv::ByteStreamStatus GatedComStubTester ::from_drvSendOut_handler(FwIndexType portNum, Fw::Buffer& sendBuffer) {
    this->pushFromPortEntry_drvSendOut(sendBuffer);
    if (this->m_retriesBeforeAnswer > 0) {
        this->m_retriesBeforeAnswer--;
        return Drv::ByteStreamStatus::SEND_RETRY;
    }
    return this->m_sendStatus;
}

void GatedComStubTester ::loadParameters(LinkState state) {
    this->clearHistory();
    this->paramSet_START_LINK(state, Fw::ParamValid::VALID);
    this->component.loadParameters();
    ASSERT_TLM_Link_SIZE(1);
    ASSERT_TLM_Link(0, state);
    ASSERT_EQ(this->component.m_open, state == LinkState::OPEN);
}

void GatedComStubTester ::connectDriver() {
    this->invoke_to_drvConnected(0);
}

void GatedComStubTester ::commandLink(LinkState state) {
    const FwSizeType responses = this->cmdResponseHistory->size();
    this->sendCmd_SET_LINK(0, 0, state);
    ASSERT_CMD_RESPONSE_SIZE(responses + 1);
    ASSERT_CMD_RESPONSE(responses, GatedComStub::OPCODE_SET_LINK, 0, Fw::CmdResponse::OK);
    ASSERT_TLM_Link(this->tlmHistory_Link->size() - 1, state);
}

void GatedComStubTester ::sendFrame() {
    const FwSizeType returned = this->fromPortHistory_dataReturnOut->size();
    Fw::Buffer buffer(this->m_storage, static_cast<FwSizeType>(STest::Pick::lowerUpper(1, sizeof(this->m_storage))));
    ComCfg::FrameContext context;
    this->invoke_to_dataIn(0, buffer, context);
    ASSERT_from_dataReturnOut_SIZE(returned + 1);
    ASSERT_from_dataReturnOut(returned, buffer, context);
}

void GatedComStubTester ::expectStatus(const Fw::Success::T* statuses, FwSizeType count) {
    ASSERT_from_comStatusOut_SIZE(count);
    for (FwSizeType i = 0; i < count; i++) {
        ASSERT_from_comStatusOut(i, Fw::Success(statuses[i]));
    }
}

void GatedComStubTester ::expectStatus(Fw::Success::T status) {
    this->expectStatus(&status, 1);
}

void GatedComStubTester ::expectNoStatus() {
    ASSERT_from_comStatusOut_SIZE(0);
}

void GatedComStubTester ::expectTelemetry() {
    ASSERT_EQ(this->component.m_framesRefused, this->m_refused);
    ASSERT_EQ(this->component.m_framesFailed, this->m_failed);
    if (this->tlmHistory_FramesRefused->size() > 0) {
        ASSERT_TLM_FramesRefused(this->tlmHistory_FramesRefused->size() - 1, this->m_refused);
    }
    if (this->tlmHistory_FramesFailed->size() > 0) {
        ASSERT_TLM_FramesFailed(this->tlmHistory_FramesFailed->size() - 1, this->m_failed);
    }
}

// ----------------------------------------------------------------------
// Tests
// ----------------------------------------------------------------------

void GatedComStubTester ::test_start_closed() {
    // Default parameter: closed, and a connected driver does not start the stack
    this->clearHistory();
    this->component.loadParameters();
    ASSERT_TLM_Link(0, LinkState::CLOSED);
    ASSERT_EVENTS_SIZE(0);
    this->connectDriver();
    this->expectNoStatus();

    // Opening reports the SUCCESS owed since start-up
    this->commandLink(LinkState::OPEN);
    ASSERT_EVENTS_LinkOpened_SIZE(1);
    ASSERT_EVENTS_LinkOpened(0, 0);
    this->expectStatus(Fw::Success::SUCCESS);
}

void GatedComStubTester ::test_start_open() {
    this->loadParameters(LinkState::OPEN);
    ASSERT_EVENTS_LinkOpened_SIZE(1);
    this->expectNoStatus();  // The driver is not connected yet
    this->connectDriver();
    this->expectStatus(Fw::Success::SUCCESS);
}

void GatedComStubTester ::test_send_and_receive() {
    this->loadParameters(LinkState::OPEN);
    this->connectDriver();
    this->clearHistory();

    this->sendFrame();
    ASSERT_from_drvSendOut_SIZE(1);
    this->expectStatus(Fw::Success::SUCCESS);
    ASSERT_TLM_SIZE(0);

    // Uplink passes in both link states; a failed receive returns the buffer
    const LinkState states[] = {LinkState::OPEN, LinkState::CLOSED};
    for (const LinkState& state : states) {
        this->clearHistory();
        this->commandLink(state);
        Fw::Buffer buffer(this->m_storage, sizeof(this->m_storage));
        ComCfg::FrameContext emptyContext;
        this->invoke_to_drvReceiveIn(0, buffer, Drv::ByteStreamStatus::OP_OK);
        ASSERT_from_dataOut_SIZE(1);
        ASSERT_from_dataOut(0, buffer, emptyContext);
        this->invoke_to_dataReturnIn(0, buffer, emptyContext);
        ASSERT_from_drvReceiveReturnOut_SIZE(1);
        ASSERT_from_drvReceiveReturnOut(0, buffer);
        this->invoke_to_drvReceiveIn(0, buffer, Drv::ByteStreamStatus::OTHER_ERROR);
        ASSERT_from_dataOut_SIZE(1);
        ASSERT_from_drvReceiveReturnOut_SIZE(2);
    }
}

void GatedComStubTester ::test_refuse_while_closed() {
    this->loadParameters(LinkState::OPEN);
    this->connectDriver();
    this->clearHistory();

    this->commandLink(LinkState::CLOSED);
    ASSERT_EVENTS_LinkClosed_SIZE(1);
    this->expectNoStatus();

    // The frame is refused: returned, not sent, FAILURE reported
    this->sendFrame();
    this->m_refused++;
    ASSERT_from_drvSendOut_SIZE(0);
    this->expectStatus(Fw::Success::FAILURE);
    this->expectTelemetry();

    // A driver reconnection while closed reports nothing
    this->connectDriver();
    this->expectStatus(Fw::Success::FAILURE);

    // Closing again changes nothing
    this->clearHistory();
    this->commandLink(LinkState::CLOSED);
    ASSERT_EVENTS_SIZE(0);
    this->expectNoStatus();

    // Opening reports one SUCCESS; opening again reports none
    this->commandLink(LinkState::OPEN);
    ASSERT_EVENTS_LinkOpened_SIZE(1);
    ASSERT_EVENTS_LinkOpened(0, 1);
    this->expectStatus(Fw::Success::SUCCESS);
    this->clearHistory();
    this->commandLink(LinkState::OPEN);
    ASSERT_EVENTS_SIZE(0);
    this->expectNoStatus();

    // And frames are sent again
    this->sendFrame();
    ASSERT_from_drvSendOut_SIZE(1);
    this->expectStatus(Fw::Success::SUCCESS);
}

void GatedComStubTester ::test_open_without_failure() {
    this->loadParameters(LinkState::OPEN);
    this->connectDriver();
    this->clearHistory();

    // No frame arrived while closed, so no failure was reported and no SUCCESS is owed
    this->commandLink(LinkState::CLOSED);
    this->clearHistory();
    this->commandLink(LinkState::OPEN);
    ASSERT_EVENTS_LinkOpened(0, 0);
    this->expectNoStatus();
}

void GatedComStubTester ::test_open_before_driver() {
    this->loadParameters(LinkState::CLOSED);
    this->clearHistory();
    this->commandLink(LinkState::OPEN);
    this->expectNoStatus();
    this->connectDriver();
    this->expectStatus(Fw::Success::SUCCESS);
}

void GatedComStubTester ::test_driver_failure() {
    this->loadParameters(LinkState::OPEN);
    this->connectDriver();
    this->clearHistory();

    this->m_sendStatus = Drv::ByteStreamStatus::OTHER_ERROR;
    this->sendFrame();
    this->m_failed++;
    ASSERT_from_drvSendOut_SIZE(1);  // No retry on an error
    this->expectStatus(Fw::Success::FAILURE);
    this->expectTelemetry();

    // Closing and opening the link does not stand in for the driver
    this->clearHistory();
    this->commandLink(LinkState::CLOSED);
    this->clearHistory();
    this->commandLink(LinkState::OPEN);
    this->expectNoStatus();

    // One SUCCESS at the reconnection, none at the next
    this->connectDriver();
    this->expectStatus(Fw::Success::SUCCESS);
    this->connectDriver();
    this->expectStatus(Fw::Success::SUCCESS);
}

void GatedComStubTester ::test_driver_retry() {
    this->loadParameters(LinkState::OPEN);
    this->connectDriver();
    this->clearHistory();

    // Retries within the limit succeed
    this->m_retriesBeforeAnswer = GatedComStub::RETRY_LIMIT - 1;
    this->sendFrame();
    ASSERT_from_drvSendOut_SIZE(static_cast<FwSizeType>(GatedComStub::RETRY_LIMIT));
    this->expectStatus(Fw::Success::SUCCESS);

    // Retries past the limit fail, and the driver must reconnect
    this->clearHistory();
    this->m_retriesBeforeAnswer = GatedComStub::RETRY_LIMIT;
    this->sendFrame();
    this->m_failed++;
    ASSERT_from_drvSendOut_SIZE(static_cast<FwSizeType>(GatedComStub::RETRY_LIMIT));
    this->expectStatus(Fw::Success::FAILURE);
    this->expectTelemetry();
    this->m_retriesBeforeAnswer = 0;
    this->clearHistory();
    this->connectDriver();
    this->expectStatus(Fw::Success::SUCCESS);
}

void GatedComStubTester ::test_driver_failure_while_closed() {
    this->loadParameters(LinkState::OPEN);
    this->connectDriver();
    this->clearHistory();

    // Refused while closed; at the opening the driver turns out to have failed
    this->commandLink(LinkState::CLOSED);
    this->sendFrame();
    this->m_refused++;
    this->clearHistory();
    this->commandLink(LinkState::OPEN);
    this->expectStatus(Fw::Success::SUCCESS);
    this->m_sendStatus = Drv::ByteStreamStatus::OTHER_ERROR;
    this->sendFrame();
    this->m_failed++;
    const Fw::Success::T expected[] = {Fw::Success::SUCCESS, Fw::Success::FAILURE};
    this->expectStatus(expected, 2);
    this->expectTelemetry();
}

void GatedComStubTester ::test_random() {
    // Model of the stack above: it sends a frame only after a SUCCESS, and must never get a second SUCCESS
    // before it has sent (Svc::ComAggregator and Svc::ComQueue assert on one)
    this->loadParameters(STest::Pick::lowerUpper(0, 1) == 1 ? LinkState::OPEN : LinkState::CLOSED);
    bool ready = false;      // The stack above may send
    bool open = this->component.m_open;
    bool connected = false;  // The driver would accept a send
    for (U32 step = 0; step < 2000; step++) {
        this->clearHistory();
        const bool couldSend = ready;
        bool sentFrame = false;
        switch (STest::Pick::lowerUpper(0, 4)) {
            case 0:
                open = true;
                this->commandLink(LinkState::OPEN);
                break;
            case 1:
                open = false;
                this->commandLink(LinkState::CLOSED);
                break;
            case 2:
                connected = true;
                this->m_sendStatus = Drv::ByteStreamStatus::OP_OK;
                this->connectDriver();
                break;
            case 3:
                // The driver loses its connection; the component learns of it at the next send
                connected = false;
                this->m_sendStatus = Drv::ByteStreamStatus::OTHER_ERROR;
                break;
            default:
                if (ready) {
                    ready = false;
                    sentFrame = true;
                    this->sendFrame();
                    if (!open) {
                        this->m_refused++;
                    } else if (!connected) {
                        this->m_failed++;
                    }
                    ASSERT_from_drvSendOut_SIZE(open ? 1 : 0);
                }
                break;
        }
        // At most one status per step, and a SUCCESS only when the stack above was waiting
        ASSERT_LE(this->fromPortHistory_comStatusOut->size(), 1U);
        if (this->fromPortHistory_comStatusOut->size() == 1) {
            const Fw::Success status = this->fromPortHistory_comStatusOut->at(0).condition;
            if (status == Fw::Success::SUCCESS) {
                ASSERT_FALSE(couldSend && !sentFrame);
                ASSERT_TRUE(open);
                ready = true;
            } else {
                ASSERT_TRUE(sentFrame);
                ASSERT_TRUE(!open || !connected);
            }
        } else {
            ASSERT_FALSE(sentFrame);
        }
        // Liveness: open and connected, the stack above is never left waiting
        if (open && connected) {
            ASSERT_TRUE(ready);
        }
        this->expectTelemetry();
    }
}

}  // namespace Operational
