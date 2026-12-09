#!/bin/bash
# Cross-compile for the Raspberry Pi (aarch64) with the libcamera backend of RpiCamera.
# Usage: AARCH64_SYSROOT=<F Prime rpi sysroot> RPICAMERA_SYSROOT=<sysroot with libcamera + libjpeg> ./xbuild.sh
set -e
: "${AARCH64_SYSROOT:?set AARCH64_SYSROOT}" "${RPICAMERA_SYSROOT:?set RPICAMERA_SYSROOT}"
cd "$(dirname "$0")"
fprime-util generate aarch64-clang-linux -f \
    -DRPICAMERA_BACKEND=LIBCAMERA -DRPICAMERA_SYSROOT="${RPICAMERA_SYSROOT}" \
    -DRUST_TARGET_TRIPLE=aarch64-unknown-linux-gnu
(cd Operational/OperationalDeployment && fprime-util build aarch64-clang-linux -j"$(nproc)")
