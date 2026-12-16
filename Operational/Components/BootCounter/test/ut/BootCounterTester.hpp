// ======================================================================
// \title  BootCounterTester.hpp
// \brief  Test harness of BootCounter
// ======================================================================

#ifndef Operational_BootCounterTester_HPP
#define Operational_BootCounterTester_HPP

#include "BootCounterGTestBase.hpp"
#include "Operational/Components/BootCounter/BootCounter.hpp"

namespace Operational {

class BootCounterTester : public BootCounterGTestBase {
  public:
    static const FwSizeType MAX_HISTORY_SIZE = 10;
    static const FwEnumStoreType TEST_INSTANCE_ID = 0;

    BootCounterTester();
    ~BootCounterTester();

    void test_new_file();
    void test_counts_each_start();
    void test_invalid_file();
    void test_short_file();
    void test_long_file();
    void test_read_failed();
    void test_store_failed();
    void test_store_failed_keeps_file();
    void test_wraps_to_one();
    void test_file_untouched_after_start();
    void test_not_configured();

  private:
    //! Configure, run once, and check the event and telemetry
    void startAndExpect(const char* fileName, U32 count, BootCountStatus status);
    static void writeFile(const U8* bytes, FwSizeType size);
    //! The file holds exactly the count and its complement, big-endian
    static void expectFile(U32 count);
    static void cleanFiles();

    void connectPorts();
    void initComponents();

    BootCounter component;
};

}  // namespace Operational

#endif
