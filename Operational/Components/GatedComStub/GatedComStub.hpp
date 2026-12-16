// ======================================================================
// \title  GatedComStub.hpp
// \brief  Communication adapter with a commanded link state; a fork of Svc::ComStub
// ======================================================================

#ifndef Operational_GatedComStub_HPP
#define Operational_GatedComStub_HPP

#include "Drv/ByteStreamDriverModel/ByteStreamStatusEnumAc.hpp"
#include "Operational/Components/GatedComStub/GatedComStubComponentAc.hpp"
#include "Os/Mutex.hpp"

namespace Operational {

class GatedComStub final : public GatedComStubComponentBase {
    friend class GatedComStubTester;

  public:
    //! Sends of one frame to a driver that answers SEND_RETRY
    static constexpr FwIndexType RETRY_LIMIT = 10;

    //! Construct object GatedComStub
    explicit GatedComStub(const char* const compName);

    //! Destroy object GatedComStub
    ~GatedComStub() override;

  private:
    // ----------------------------------------------------------------------
    // Handler implementations
    // ----------------------------------------------------------------------

    //! A frame to send: sent to the driver when the link is open, refused when it is closed
    void dataIn_handler(FwIndexType portNum, Fw::Buffer& sendBuffer, const ComCfg::FrameContext& context) override;

    //! The driver is connected
    void drvConnected_handler(FwIndexType portNum) override;

    //! Data received by the driver: passed on whatever the link state
    void drvReceiveIn_handler(FwIndexType portNum,
                              Fw::Buffer& recvBuffer,
                              const Drv::ByteStreamStatus& recvStatus) override;

    //! Return of a buffer sent on dataOut
    void dataReturnIn_handler(FwIndexType portNum, Fw::Buffer& fwBuffer, const ComCfg::FrameContext& context) override;

    //! Handler for command SET_LINK
    void SET_LINK_cmdHandler(FwOpcodeType opCode, U32 cmdSeq, const Operational::LinkState& state) override;

    //! Applies START_LINK once the parameters are loaded
    void parametersLoaded() override;

    // ----------------------------------------------------------------------
    // Helpers; each is called with m_lock held
    // ----------------------------------------------------------------------

    //! Set the link state, with its event and telemetry
    void setLink(const LinkState& state);

    //! Report SUCCESS if one is owed, the link is open and the driver is connected
    void reportRecovery();

    //! Send a frame to the driver; returns whether it was sent
    bool sendToDriver(Fw::Buffer& sendBuffer);

    Os::Mutex m_lock;                //!< Guards the members below and the order of the reported statuses
    bool m_open = false;             //!< The link is open
    bool m_driverReady = false;      //!< The driver reported connected and has not failed since
    bool m_successOwed = true;       //!< A SUCCESS must be reported before another frame can arrive
    U32 m_framesRefused = 0;         //!< Frames refused since start-up
    U32 m_framesFailed = 0;          //!< Frames the driver failed to send since start-up
    U32 m_refusedSinceClose = 0;     //!< Frames refused since the link was last closed
};

}  // namespace Operational

#endif
