// ======================================================================
// \title  DpBurst.hpp
// \brief  Test source of data products in bursts
// ======================================================================

#ifndef Operational_DpBurst_HPP
#define Operational_DpBurst_HPP

#include "Operational/Components/DpBurst/DpBurstComponentAc.hpp"

namespace Operational {

class DpBurst final : public DpBurstComponentBase {
    friend class DpBurstTester;

  public:
    //! Most products in a burst
    static constexpr U16 MAX_COUNT = 64;
    //! Most fill bytes in a product
    static constexpr U32 MAX_SIZE_BYTES = 65536;
    //! Fill bytes in one record; the last record of a product may be shorter
    static constexpr U32 CHUNK_BYTES = 256;
    //! Ticks in a row without a product buffer after which a burst is given up
    static constexpr U32 MAX_WAIT_TICKS = 100;

    explicit DpBurst(const char* compName);
    ~DpBurst() = default;

    //! Size of the data of a product holding `size` fill bytes: its records with their identifiers and lengths
    static FwSizeType dataSize(U32 size);

  private:
    void run_handler(FwIndexType portNum, U32 context) override;
    void BURST_cmdHandler(FwOpcodeType opCode, U32 cmdSeq, U16 count, U32 size, FwDpPriorityType priority) override;
    void STOP_cmdHandler(FwOpcodeType opCode, U32 cmdSeq) override;

    //! Fill one product of the burst in progress and hand it to the writer
    void writeProduct(DpContainer& container);
    //! A time tag after that of every product written before: the tag is part of the name of the product file
    Fw::Time nextTimeTag();
    void endBurst();

    U8 m_fill[CHUNK_BYTES];           //!< The fill pattern, set once
    U32 m_burst = 0;                  //!< Bursts started
    U16 m_count = 0;                  //!< Products commanded for the burst in progress
    U16 m_remaining = 0;              //!< Products still to write; above 0 while a burst is in progress
    U32 m_size = 0;                   //!< Fill bytes in each product of the burst in progress
    FwDpPriorityType m_priority = 0;  //!< Priority of the burst in progress
    U32 m_ticks = 0;                  //!< Ticks of the burst in progress
    U32 m_burstWaits = 0;             //!< Ticks of the burst in progress that ended without a buffer
    U32 m_waitTicks = 0;              //!< Ticks in a row without a buffer
    U32 m_written = 0;                //!< Products written since start-up
    U32 m_bufferWaits = 0;            //!< Ticks ended without a buffer since start-up
    Fw::Time m_lastTag;               //!< Time tag of the last product written
    bool m_tagged = false;            //!< m_lastTag is set
};

}  // namespace Operational

#endif
