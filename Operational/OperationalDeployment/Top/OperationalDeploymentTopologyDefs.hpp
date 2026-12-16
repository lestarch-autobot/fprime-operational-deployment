// ======================================================================
// \title  OperationalDeploymentTopologyDefs.hpp
// \brief required header file containing the required definitions for the topology autocoder
//
// ======================================================================
#ifndef OPERATIONALDEPLOYMENT_OPERATIONALDEPLOYMENTTOPOLOGYDEFS_HPP
#define OPERATIONALDEPLOYMENT_OPERATIONALDEPLOYMENTTOPOLOGYDEFS_HPP

// Subtopology PingEntries includes
#include "Svc/Subtopologies/CdhCore/PingEntries.hpp"
#include "Svc/Subtopologies/ComCcsds/PingEntries.hpp"
#include "Svc/Subtopologies/DataProducts/PingEntries.hpp"
#include "Svc/Subtopologies/FileHandlingCfdp/PingEntries.hpp"
#include "fprime-sensors/RpiCamera/Subtopology/PingEntries.hpp"

// SubtopologyTopologyDefs includes
#include "Svc/Subtopologies/CdhCore/SubtopologyTopologyDefs.hpp"
#include "Svc/Subtopologies/ComCcsds/SubtopologyTopologyDefs.hpp"
#include "Svc/Subtopologies/DataProducts/SubtopologyTopologyDefs.hpp"
#include "Svc/Subtopologies/DpCompression/SubtopologyTopologyDefs.hpp"
#include "Svc/Subtopologies/FileHandlingCfdp/SubtopologyTopologyDefs.hpp"
#include "fprime-sensors/Bmp280/Subtopology/SubtopologyTopologyDefs.hpp"
#include "fprime-sensors/MpuImu/Subtopology/SubtopologyTopologyDefs.hpp"
#include "fprime-sensors/NmeaGps/Subtopology/SubtopologyTopologyDefs.hpp"
#include "fprime-sensors/RpiCamera/Subtopology/SubtopologyTopologyDefs.hpp"

// ComCcsds Enum Includes
#include "Svc/Subtopologies/ComCcsds/Ports_ComBufferQueueEnumAc.hpp"
#include "Svc/Subtopologies/ComCcsds/Ports_ComPacketQueueEnumAc.hpp"

// Include autocoded FPP constants
#include "Operational/OperationalDeployment/Top/FppConstantsAc.hpp"

/**
 * \brief required ping constants
 *
 * The topology autocoder requires a WARN and FATAL constant definition for each component that supports the health-ping
 * interface. These are expressed as enum constants placed in a namespace named for the component instance. These
 * are all placed in the PingEntries namespace.
 *
 * Each constant specifies how many missed pings are allowed before a WARNING_HI/FATAL event is triggered. In the
 * following example, the health component will emit a WARNING_HI event if the component instance cmdDisp does not
 * respond for 3 pings and will FATAL if responses are not received after a total of 5 pings.
 *
 * ```c++
 * namespace PingEntries {
 * namespace cmdDisp {
 *     enum { WARN = 3, FATAL = 5 };
 * }
 * }
 * ```
 */
namespace PingEntries {
namespace Operational_rateGroup_10Hz {
enum { WARN = 3, FATAL = 5 };
}
namespace Operational_rateGroup_1Hz {
enum { WARN = 3, FATAL = 5 };
}
namespace Operational_rateGroup_0_25Hz {
enum { WARN = 3, FATAL = 5 };
}
namespace Operational_eventLoggerDp {
enum { WARN = 3, FATAL = 5 };
}
namespace Operational_tlmLoggerDp {
enum { WARN = 3, FATAL = 5 };
}
namespace Operational_seqScheduler {
enum { WARN = 3, FATAL = 5 };
}
namespace Operational_collectScheduler {
enum { WARN = 3, FATAL = 5 };
}
}  // namespace PingEntries

// Definitions are placed within the same namespace as the FPP module that contains the topology.
namespace Operational {

/**
 * \brief required type definition to carry state
 *
 * The topology autocoder requires an object that carries state with the name `Operational::TopologyState`. Only the
 * type definition is required by the autocoder and the contents of this object are otherwise opaque to the autocoder.
 * The contents are entirely up to the definition of the project. This deployment uses subtopologies.
 */
struct TopologyState {
    const char* hostname;                                 //!< Hostname for TCP communication
    U16 port;                                             //!< Port for TCP communication
    CdhCore::SubtopologyState cdhCore;                    //!< Subtopology state for CdhCore
    ComCcsds::SubtopologyState comCcsds;                  //!< Subtopology state for ComCcsds
    DataProducts::SubtopologyState dataProducts;          //!< Subtopology state for DataProducts
    FileHandlingCfdp::SubtopologyState fileHandlingCfdp;  //!< Subtopology state for FileHandlingCfdp
    Bmp280::SubtopologyState bmp;                         //!< BMP280 SPI bus and chip select
    MpuImu::SubtopologyState mpu;                         //!< MPU IMU I2C device
    NmeaGps::SubtopologyState gps;                        //!< GPS UART device and baud rate
    RpiCamera::SubtopologyState rpiCamera;                //!< Subtopology state for RpiCamera
};

namespace PingEntries = ::PingEntries;
}  // namespace Operational

#endif
