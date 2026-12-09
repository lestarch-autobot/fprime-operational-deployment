// ======================================================================
// \title  OperationalDeploymentTopology.cpp
// \brief cpp file containing the topology instantiation code
//
// ======================================================================
// Provides access to autocoded functions
#include <Operational/OperationalDeployment/Top/OperationalDeploymentTopologyAc.hpp>

// Necessary project-specified types
#include <Fw/Types/MallocAllocator.hpp>
#include <Os/FileSystem.hpp>

// Public functions for use in main program are namespaced with deployment module Operational
// This is also the namespace where the topology components are instantiated by FPP.
// Allocator of the deployment. At global scope: the NmeaGps subtopology of fprime-sensors declares it
// there (`extern Fw::MallocAllocator mallocator;`).
Fw::MallocAllocator mallocator;

namespace Operational {

// Rate group timing: base clock interval and divisors are coupled to rate group names
const Fw::TimeInterval rateGroupInterval(0, 100000);  // 10Hz base clock
Svc::RateGroupDriver::DividerSet rateGroupDivisorsSet{{{1, 0}, {10, 0}, {40, 0}}};
// Divisors: 10Hz, 1Hz, 0.25Hz

// Context tokens for rate group members (unused, set to zero)
Svc::ActiveRateGroup::ContextArray rateGroup_10HzContext(0);
Svc::ActiveRateGroup::ContextArray rateGroup_1HzContext(0);
Svc::ActiveRateGroup::ContextArray rateGroup_0_25HzContext(0);

// Relative to the working directory of the process
constexpr const char* CFDP_RX_DIRECTORY = "uplink";

// Parameter file that carries rx_dir: the build writes it beside the binary from PrmDb.json
constexpr const char* PARAMETER_FILE = "PrmDb.dat";

enum TopologyConstants {
    COMM_PRIORITY = 34,
};

/**
 * \brief configure/setup components in project-specific way
 *
 * This is a *helper* function which configures/sets up each component requiring project specific input. This includes
 * allocating resources, passing-in arguments, etc. This function may be inlined into the topology setup function if
 * desired, but is extracted here for clarity.
 */
void configureTopology() {
    // Rate group driver needs a divisor list
    rateGroupDriver.configure(rateGroupDivisorsSet);

    // Rate groups require context arrays.
    rateGroup_10Hz.configure(rateGroup_10HzContext);
    rateGroup_1Hz.configure(rateGroup_1HzContext);
    rateGroup_0_25Hz.configure(rateGroup_0_25HzContext);

    // The subtopology leaves the file services unrestricted ("/"). Confine ground-commanded file
    // management and parameter files to the working directory of the process.
    FileHandlingCfdp::fileManager.configure(".");
    FileHandlingCfdp::prmDb.configureSandbox(".");

    // Directory that receives CFDP uplinks: the rx_dir of both channels in PrmDb.json. CfdpManager
    // rejects a destination outside it, and does not create it.
    const Os::FileSystem::Status directoryStatus = Os::FileSystem::createDirectory(CFDP_RX_DIRECTORY);
    if ((directoryStatus != Os::FileSystem::OP_OK) && (directoryStatus != Os::FileSystem::ALREADY_EXISTS)) {
        Fw::Logger::log("[WARNING] Cannot create %s (status %d): CFDP uplinks will fail\n", CFDP_RX_DIRECTORY,
                        static_cast<int>(directoryStatus));
    }

    // The compiled-in rx_dir of CfdpManager is empty, which accepts any destination
    if (!Os::FileSystem::exists(PARAMETER_FILE)) {
        Fw::Logger::log("[WARNING] No %s in the working directory: CFDP uplink is NOT confined to %s\n", PARAMETER_FILE,
                        CFDP_RX_DIRECTORY);
    }
}

void setupTopology(const TopologyState& state) {
    // Autocoded initialization. Function provided by autocoder.
    initComponents(state);
    // Autocoded id setup. Function provided by autocoder.
    setBaseIds();
    // Autocoded connection wiring. Function provided by autocoder.
    connectComponents();
    // Autocoded command registration. Function provided by autocoder.
    regCommands();
    // Autocoded configuration. Function provided by autocoder.
    configComponents(state);
    if (state.hostname != nullptr && state.port != 0) {
        comDriver.configure(state.hostname, state.port);
    }
    // Project-specific component configuration. Function provided above. May be inlined, if desired.
    configureTopology();
    // Autocoded parameter read from file. Function provided by autocoder.
    readParameters();
    // Autocoded parameter loading. Function provided by autocoder.
    loadParameters();
    // Autocoded task kick-off (active components). Function provided by autocoder.
    startTasks(state);
    // Initialize socket communication if and only if there is a valid specification
    if (state.hostname != nullptr && state.port != 0) {
        Os::TaskString name("ReceiveTask");
        // Uplink is configured for receive so a socket task is started
        comDriver.start(name, COMM_PRIORITY, Default::STACK_SIZE);
    }
}

void startRateGroups() {
    // Blocks until stopRateGroups() is called (e.g. from signal handler)
    timer.startTimer(rateGroupInterval);
}

void stopRateGroups() {
    timer.quit();
}

void teardownTopology(const TopologyState& state) {
    // Autocoded (active component) task clean-up. Functions provided by topology autocoder.
    stopTasks(state);
    freeThreads(state);

    // Other task clean-up.
    comDriver.stop();
    (void)comDriver.join();

    tearDownComponents(state);
    deinitComponents(state);
}
};  // namespace Operational
