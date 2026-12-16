/*
 * DpCatalogCfg.hpp:
 *
 * Configuration settings of DpCatalog. Override of lib/fprime/default/config/DpCatalogCfg.hpp.
 */

#ifndef SVC_DPCATALOG_CONFIG_HPP_
#define SVC_DPCATALOG_CONFIG_HPP_
#include <Fw/FPrimeBasicTypes.hpp>

namespace Svc {
// Maximum number of directories where data products can be stored
static const FwIndexType DP_MAX_DIRECTORIES = 2;
// Maximum number of data products on board, sent or not: a product keeps its slot until it is deleted.
// Three days of operation are about 150 pictures, 1,550 containers of recorded telemetry (100 packets each)
// and the containers of events; the default is 127.
static const FwIndexType DP_MAX_FILES = 4096;
}  // namespace Svc

#endif /* SVC_DPCATALOG_CONFIG_HPP_ */
