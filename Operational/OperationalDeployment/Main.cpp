// ======================================================================
// \title  Main.cpp
// \brief main program for the F' application. Intended for CLI-based systems (Linux, macOS)
//
// ======================================================================
// Used to access topology functions
#include <Operational/OperationalDeployment/Top/OperationalDeploymentTopology.hpp>
// OSAL initialization
#include <Os/Os.hpp>
// Used for signal handling shutdown
#include <signal.h>
// Used for command line argument processing
#include <getopt.h>
// Used for atoi
#include <cstdlib>
// Used for logging to the console
#include <Fw/Logger/Logger.hpp>

/**
 * \brief print command line help message
 *
 * This will print a command line help message including the available command line arguments.
 *
 * @param app: name of application
 */
void print_usage(const char* app) {
    Fw::Logger::log(
        "Usage: ./%s [options]\n-a\thostname/IP address\n-p\tport_number\n"
        "-i\tIMU I2C device\n-g\tGPS UART device\n-b\tGPS baud rate\n",
        app);
}

/**
 * \brief shutdown topology cycling on signal
 *
 * The reference topology allows for a simulated cycling of the rate groups. This simulated cycling needs to be stopped
 * in order for the program to shutdown. This is done via handling signals such that it is performed via Ctrl-C
 *
 * @param signum
 */
static void signalHandler(int signum) {
    Operational::stopRateGroups();
}

/**
 * \brief execute the program
 *
 * This F´ program is designed to run in standard environments (e.g. Linux/macOs running on a laptop). Thus it uses
 * command line inputs to specify how to connect.
 *
 * @param argc: argument count supplied to program
 * @param argv: argument values supplied to program
 * @return: 0 on success, something else on failure
 */
int main(int argc, char* argv[]) {
    I32 option = 0;
    CHAR* hostname = nullptr;
    U16 port_number = 0;
    const CHAR* imu_device = "/dev/i2c-1";
    const CHAR* gps_device = "/dev/ttyACM0";
    U32 gps_baud = 9600;

    Os::init();

    // Loop while reading the getopt supplied options
    while ((option = getopt(argc, argv, "hp:a:i:g:b:")) != -1) {
        switch (option) {
            // Handle the -a argument for address/hostname
            case 'a':
                hostname = optarg;
                break;
            // Handle the -p port number argument
            case 'p':
                port_number = static_cast<U16>(atoi(optarg));
                break;
            // Handle the -i IMU I2C device argument
            case 'i':
                imu_device = optarg;
                break;
            // Handle the -g GPS UART device argument
            case 'g':
                gps_device = optarg;
                break;
            // Handle the -b GPS baud rate argument
            case 'b':
                gps_baud = static_cast<U32>(atoi(optarg));
                break;
            // Cascade intended: help output
            case 'h':
            // Cascade intended: help output
            case '?':
            // Default case: output help and exit
            default:
                print_usage(argv[0]);
                return (option == 'h') ? 0 : 1;
        }
    }
    // Object for communicating state to the topology
    Operational::TopologyState inputs;
    inputs.hostname = hostname;
    inputs.port = port_number;
    // Devices of the Raspberry Pi bench: BMP280 on SPI bus 0, chip select 0
    inputs.bmp.device.device = 0;
    inputs.bmp.device.select = 0;
    inputs.mpu.device = imu_device;
    inputs.gps.device = gps_device;
    inputs.gps.baud = gps_baud;

    // Setup program shutdown via Ctrl-C
    signal(SIGINT, signalHandler);
    signal(SIGTERM, signalHandler);
    Fw::Logger::log("Hit Ctrl-C to quit\n");

    // Setup, cycle, and teardown topology
    Operational::setupTopology(inputs);
    Operational::startRateGroups();
    Operational::teardownTopology(inputs);
    Fw::Logger::log("Exiting...\n");
    return 0;
}
