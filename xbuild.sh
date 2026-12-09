#!/bin/bash
# Cross-compile for the Raspberry Pi (aarch64) with the libcamera backend of RpiCamera.
# Usage: AARCH64_SYSROOT=<F Prime rpi sysroot> RPICAMERA_SYSROOT=<sysroot with libcamera + libjpeg> \
#        ZLIB_SYSROOT=<sysroot with the arm64 zlib1g-dev> ./xbuild.sh
# zlib (data product compression) is linked statically.
set -e
: "${AARCH64_SYSROOT:?set AARCH64_SYSROOT}" "${RPICAMERA_SYSROOT:?set RPICAMERA_SYSROOT}" "${ZLIB_SYSROOT:?set ZLIB_SYSROOT}"
cd "$(dirname "$0")"
fprime-util generate aarch64-clang-linux -f \
    -DRPICAMERA_BACKEND=LIBCAMERA -DRPICAMERA_SYSROOT="${RPICAMERA_SYSROOT}" \
    -DZLIB_LIBRARY="${ZLIB_SYSROOT}/usr/lib/aarch64-linux-gnu/libz.a" -DZLIB_INCLUDE_DIR="${ZLIB_SYSROOT}/usr/include" \
    -DRUST_TARGET_TRIPLE=aarch64-unknown-linux-gnu
(cd Operational/OperationalDeployment && fprime-util build aarch64-clang-linux -j"$(nproc)")
