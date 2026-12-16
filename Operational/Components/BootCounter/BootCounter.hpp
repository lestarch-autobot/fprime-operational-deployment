// ======================================================================
// \title  BootCounter.hpp
// \brief  Counts the starts of the software in a file read and written once, at start-up
// ======================================================================

#ifndef Operational_BootCounter_HPP
#define Operational_BootCounter_HPP

#include "Fw/Types/FileNameString.hpp"
#include "Operational/Components/BootCounter/BootCounterComponentAc.hpp"

namespace Operational {

class BootCounter final : public BootCounterComponentBase {
    friend class BootCounterTester;

  public:
    //! Bytes of the file: the count, then its complement, each big-endian
    enum : FwSizeType { FILE_SIZE = 8 };

    //! Construct object BootCounter
    explicit BootCounter(const char* const compName);

    //! Destroy object BootCounter
    ~BootCounter() override;

    //! Count this start: read the file, increment the count and store it. Call once, before the rate groups
    //! start. The file is not touched afterwards.
    void configure(const Fw::ConstStringBase& fileName);

    //! Starts counted, this one included; 0 before configure
    //! (also 0 when the file could not be read)
    U32 getCount() const;

  private:
    //! Rate group tick: reports the count, and the start-up event once
    void run_handler(FwIndexType portNum, U32 context) override;

    //! Read the stored count; false when the file is missing (status NEW_FILE), has invalid content
    //! (INVALID_FILE) or could not be read (READ_FAILED)
    static bool readCount(const Fw::ConstStringBase& fileName, U32& count, BootCountStatus& status);

    //! Store the count in a temporary file, then move it over the file
    static bool storeCount(const Fw::ConstStringBase& fileName, U32 count);

    U32 m_count = 0;                                          //!< Starts counted
    BootCountStatus m_status = BootCountStatus::NOT_COUNTED;  //!< Result of configure
    U32 m_startTime = 0;                                      //!< Seconds at the first run
    bool m_reported = false;  //!< The start-up event was sent
};

}  // namespace Operational

#endif
