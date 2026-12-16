// ======================================================================
// \title  DpBurstTester.hpp
// \brief  Test harness of DpBurst
// ======================================================================

#ifndef Operational_DpBurstTester_HPP
#define Operational_DpBurstTester_HPP

#include <vector>

#include "DpBurstGTestBase.hpp"
#include "Operational/Components/DpBurst/DpBurst.hpp"

namespace Operational {

class DpBurstTester : public DpBurstGTestBase {
  public:
    static const FwSizeType MAX_HISTORY_SIZE = 2000;
    static const FwEnumStoreType TEST_INSTANCE_ID = 0;

    DpBurstTester();
    ~DpBurstTester() = default;

    void test_burst();
    void test_smallest_and_largest();
    void test_refused();
    void test_busy();
    void test_waits_for_buffers();
    void test_gives_up_without_buffers();
    void test_waits_in_a_row_only();
    void test_stop();
    void test_idle();
    void test_time_tags_differ();

  private:
    Fw::Success::T productGet_handler(FwDpIdType id, FwSizeType dataSize, Fw::Buffer& buffer) override;

    void connectPorts();
    void initComponents();
    //! Send BURST and check the response
    void burst(U16 count, U32 size, FwDpPriorityType priority, Fw::CmdResponse response);
    //! One rate group tick with `buffers` product buffers available
    void tick(U32 buffers);
    //! Check product `sent` of the send history: header record, fill records, priority and size
    void expectProduct(FwSizeType sent, U32 burst, U16 index, U16 count, U32 size, FwDpPriorityType priority);

    DpBurst component;
    std::vector<std::vector<U8>> m_buffers;  //!< Backing store of every buffer handed out
    U32 m_available = 0;                     //!< Buffers the next requests may still take
};

}  // namespace Operational

#endif
