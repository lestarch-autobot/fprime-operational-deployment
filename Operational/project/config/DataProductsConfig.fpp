# Configuration of the standard Svc DataProducts subtopology for this deployment. It is a copy of
# lib/fprime-sensors/fprime-sensors/RpiCamera/Subtopology/DataProductsConfig/DataProductsConfig.fpp (itself
# a copy of the file of nasa/fprime at commit 83221ba with buffers sized for an image) with the queues and
# the buffer count raised so that a burst of 10 products is taken at once. A configuration override replaces the
# whole file: compare it with that file when F Prime is updated.
module DataProductsConfig {
    #Base ID for the DataProducts Subtopology, all components are offsets from this base ID
    constant BASE_ID = 0x04000000

    module QueueSizes {
        # A burst of 10 products (dpBurst) reaches each of these queues while the recorders and the
        # camera write theirs: a full queue is an assertion, so each holds twice the burst. dpMgr takes
        # as many products in one tick as there are buffers (16), from a rate group of higher priority.
        # dpCat is told of each product written, and no buffer bounds that. While it builds the catalog it
        # handles none of these messages, and the build itself makes products: it emits two events for each
        # file, which eventLoggerDp records 100 to a product, so a build of a full catalog (DP_MAX_FILES,
        # 4096) writes 82 products of its own events. The queue holds twice that, plus the largest burst
        # (64). Raise it with DP_MAX_FILES or when eventLoggerDp records fewer events per product
        constant dpCat    = 232
        constant dpMgr  = 40
        constant dpWriter   = 20
        constant dpBufferAccumulator = 20
        constant dpBufferManager   = 10
    }


    module StackSizes {
        constant dpCat    = 64 * 1024
        constant dpMgr  = 64 * 1024
        constant dpWriter   = 64 * 1024
        constant dpBufferAccumulator = 64 * 1024
        constant dpBufferManager   = 64 * 1024
    }

    module Priorities {
        constant dpCat    = 24
        constant dpMgr  = 23
        constant dpWriter   = 22
        constant dpBufferAccumulator = 21
        # dpBufferManager is passive; this value is kept for projects that use
        # the shared DataProducts config constants.
        constant dpBufferManager  = 21
    }

    module CpuAffinities {
        constant dpCat    = Os.TASK_DEFAULT
        constant dpMgr  = Os.TASK_DEFAULT
        constant dpWriter   = Os.TASK_DEFAULT
        constant dpBufferAccumulator = Os.TASK_DEFAULT
        # dpBufferManager is intentionally omitted because it is passive.
    }

    module BufferAccumulator {
        constant allocatorId   = 301
        constant maxNumBuffers = 20
    }

    # Buffer management constants
    module BuffMgr {
        # RpiCamera: the standard subtopology gives its buffer manager one bin, so every
        # buffer has the size of the largest image container. 8 MiB holds a JPEG of the
        # 4608 x 2592 pixels of a Camera Module 3 at the automatic IMAGE_SIZE_LIMIT
        # (width x height / 2 + 65536 = 6 037 504 bytes) and the container overhead.
        # 16 buffers: a burst of 10 products, the two recorders, the sensor products and an image
        # at once. Memory taken at start: dpBufferStoreSize x dpBufferStoreCount (128 MiB).
        constant dpBufferStoreSize  = 8 * 1024 * 1024
        constant dpBufferStoreCount = 16
        constant dpBufferManagerId  = 300
    }

    # Directory and file paths
    module Paths {
        constant dpDir    = "./DpCat"
        constant dpState  = "./DpCat/DpState.dat"
    }
}
