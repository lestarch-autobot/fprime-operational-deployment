// ======================================================================
// \title  GatedComStub.cpp
// \brief  Communication adapter with a commanded link state; a fork of Svc::ComStub
// ======================================================================

#include "Operational/Components/GatedComStub/GatedComStub.hpp"
#include <Fw/Logger/Logger.hpp>
#include "Fw/Types/Assert.hpp"

namespace Operational {

GatedComStub::GatedComStub(const char* const compName) : GatedComStubComponentBase(compName) {}

GatedComStub::~GatedComStub() {}

// ----------------------------------------------------------------------
// Handler implementations
// ----------------------------------------------------------------------

void GatedComStub::dataIn_handler(const FwIndexType portNum,
                                  Fw::Buffer& sendBuffer,
                                  const ComCfg::FrameContext& context) {
    Os::ScopeLock lock(this->m_lock);
    // The stack above sends one frame per SUCCESS, so no frame arrives while a SUCCESS is owed
    FW_ASSERT(!this->m_successOwed || !this->isConnected_comStatusOut_OutputPort(0));
    bool sent = false;
    if (this->m_open) {
        sent = this->sendToDriver(sendBuffer);
        if (!sent) {
            this->m_framesFailed++;
            this->tlmWrite_FramesFailed(this->m_framesFailed);
        }
    } else {
        this->m_framesRefused++;
        this->m_refusedSinceClose++;
        this->tlmWrite_FramesRefused(this->m_framesRefused);
    }
    this->m_successOwed = !sent;
    this->dataReturnOut_out(0, sendBuffer, context);
    Fw::Success status = sent ? Fw::Success::SUCCESS : Fw::Success::FAILURE;
    this->comStatusOut_out(0, status);
}

void GatedComStub::drvConnected_handler(const FwIndexType portNum) {
    Os::ScopeLock lock(this->m_lock);
    this->m_driverReady = true;
    this->reportRecovery();
}

void GatedComStub::drvReceiveIn_handler(const FwIndexType portNum,
                                        Fw::Buffer& recvBuffer,
                                        const Drv::ByteStreamStatus& recvStatus) {
    if (recvStatus != Drv::ByteStreamStatus::OP_OK) {
        this->drvReceiveReturnOut_out(0, recvBuffer);
    } else {
        ComCfg::FrameContext emptyContext;  // Nothing is known about the received bytes
        this->dataOut_out(0, recvBuffer, emptyContext);
    }
}

void GatedComStub::dataReturnIn_handler(FwIndexType portNum, Fw::Buffer& fwBuffer, const ComCfg::FrameContext& context) {
    this->drvReceiveReturnOut_out(0, fwBuffer);
}

void GatedComStub::SET_LINK_cmdHandler(FwOpcodeType opCode, U32 cmdSeq, const Operational::LinkState& state) {
    {
        Os::ScopeLock lock(this->m_lock);
        this->setLink(state);
    }
    this->cmdResponse_out(opCode, cmdSeq, Fw::CmdResponse::OK);
}

void GatedComStub::parametersLoaded() {
    Fw::ParamValid valid = Fw::ParamValid::INVALID;
    const LinkState state = this->paramGet_START_LINK(valid);
    if (valid == Fw::ParamValid::VALID || valid == Fw::ParamValid::DEFAULT) {
        Os::ScopeLock lock(this->m_lock);
        this->setLink(state);
    }
}

// ----------------------------------------------------------------------
// Helpers
// ----------------------------------------------------------------------

void GatedComStub::setLink(const LinkState& state) {
    const bool open = (state == LinkState::OPEN);
    if (open != this->m_open) {
        this->m_open = open;
        if (open) {
            this->log_ACTIVITY_HI_LinkOpened(this->m_refusedSinceClose);
        } else {
            this->m_refusedSinceClose = 0;
            this->log_ACTIVITY_HI_LinkClosed();
        }
    }
    this->tlmWrite_Link(state);
    this->reportRecovery();
}

void GatedComStub::reportRecovery() {
    if (this->m_successOwed && this->m_open && this->m_driverReady && this->isConnected_comStatusOut_OutputPort(0)) {
        this->m_successOwed = false;
        Fw::Success success = Fw::Success::SUCCESS;
        this->comStatusOut_out(0, success);
    }
}

bool GatedComStub::sendToDriver(Fw::Buffer& sendBuffer) {
    Drv::ByteStreamStatus sendStatus = Drv::ByteStreamStatus::SEND_RETRY;
    for (FwIndexType i = 0; sendStatus == Drv::ByteStreamStatus::SEND_RETRY && i < RETRY_LIMIT; i++) {
        sendStatus = this->drvSendOut_out(0, sendBuffer);
    }
    const bool sent = (sendStatus == Drv::ByteStreamStatus::OP_OK);
    if (!sent) {
        // The driver must report connected again before a SUCCESS is reported
        this->m_driverReady = false;
        if (sendStatus == Drv::ByteStreamStatus::SEND_RETRY) {
            Fw::Logger::log("GatedComStub RETRY_LIMIT exceeded, skipped sending data\n");
        }
    }
    return sent;
}

}  // namespace Operational
