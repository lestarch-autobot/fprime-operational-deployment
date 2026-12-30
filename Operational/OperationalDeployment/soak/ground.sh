#!/bin/sh
# The ground service of the soak (ground-command of the soak-setup action of fprime-actions): the conductor,
# which starts fprime-yamcs and the link emulator, keeps the stress plan and runs the test of each pass.
# Runs in the install directory of the soak, with its Python environment first on PATH. The morning test
# builds sequences: cargo and fprime-wasm of the service user are added to PATH.
set -eu
PATH="${PATH}:${HOME}/.cargo/bin"
export PATH
exec fprime-operational-ground conduct "soak/${1:-stress-context.json}" --config fprime-gds.yml --tests test/ops
