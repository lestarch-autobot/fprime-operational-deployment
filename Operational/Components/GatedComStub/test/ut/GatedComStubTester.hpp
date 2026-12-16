// ======================================================================
// \title  GatedComStubTester.hpp
// \brief  Test harness of GatedComStub
// ======================================================================

#ifndef Operational_GatedComStubTester_HPP
#define Operational_GatedComStubTester_HPP

#include "GatedComStubGTestBase.hpp"
#include "Operational/Components/GatedComStub/GatedComStub.hpp"

namespace Operational {

class GatedComStubTester : public GatedComStubGTestBase {
  public:
    static const FwSizeType MAX_HISTORY_SIZE = 2100;
    static const FwEnumStoreType TEST_INSTANCE_ID = 0;
    static const FwSizeType TEST_INSTANCE_QUEUE_DEPTH = 10;

    GatedComStubTester();
    ~GatedComStubTester() = default;

    // Tests
    void test_start_closed();
    void test_start_open();
    void test_send_and_receive();
    void test_refuse_while_closed();
    void test_open_without_failure();
    void test_open_before_driver();
    void test_driver_failure();
    void test_driver_retry();
    void test_driver_failure_while_closed();
    void test_random();

  private:
    // Helpers
    void loadParameters(LinkState state);  //!< Load START_LINK and check the state that results
    void connectDriver();                  //!< The driver reports connected
    void commandLink(LinkState state);     //!< SET_LINK, checked OK
    void sendFrame();                      //!< A frame on dataIn, checked returned
    void expectStatus(const Fw::Success::T* statuses, FwSizeType count);  //!< The statuses since clearHistory
    void expectStatus(Fw::Success::T status);
    void expectNoStatus();
    void expectTelemetry();  //!< Component counters against the shadow counters

    Drv::ByteStreamStatus from_drvSendOut_handler(FwIndexType portNum, Fw::Buffer& sendBuffer) override;

    void connectPorts();
    void initComponents();

    GatedComStub component;
    Drv::ByteStreamStatus m_sendStatus = Drv::ByteStreamStatus::OP_OK;  //!< Answer of the driver
    FwIndexType m_retriesBeforeAnswer = 0;  //!< SEND_RETRY answers given before m_sendStatus
    U8 m_storage[16];
    U32 m_refused = 0;  //!< Shadow of FramesRefused
    U32 m_failed = 0;   //!< Shadow of FramesFailed
};

}  // namespace Operational

#endif
