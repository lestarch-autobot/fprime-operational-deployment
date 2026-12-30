#!/bin/sh
# Assembles the artifact of the soak-setup action of fprime-actions from a built checkout:
#   soak/assemble.sh <directory to write>
# Run from the root of the repository after the flight build (build-artifacts/), the sequence build
# (seq/target) and the scheduler table (seqSched.tbl in the root). The layout is in soak/README.md.
set -eu
out="${1:?directory to write}"
root=$(cd "$(dirname "$0")/../../.." && pwd)
deployment="${root}/Operational/OperationalDeployment"
build=$(ls -d "${root}"/build-artifacts/*/Operational_OperationalDeployment)
wasm="${deployment}/seq/target/wasm32v1-none/release"
for needed in "${build}/bin/Operational_OperationalDeployment" "${build}/bin/PrmDb.dat" \
    "${wasm}/startup.wasm" "${root}/seqSched.tbl"; do
    [ -f "${needed}" ] || { echo "assemble: missing ${needed}" >&2; exit 1; }
done
rm -rf "${out}"
mkdir -p "${out}/flight/uplink" "${out}/ground/test" "${out}/build-artifacts/Linux/Operational_OperationalDeployment/bin"

# The flight binary and the dictionary, where the action looks for them
cp "${build}/bin/Operational_OperationalDeployment" "${out}/build-artifacts/Linux/Operational_OperationalDeployment/bin/"
cp -r "${build}/dict" "${out}/build-artifacts/Linux/Operational_OperationalDeployment/"

# What the flight software reads from its working directory. The table of the collection scheduler is not
# shipped: with a startup.wasm row in both tables the start aborts on the double catalog build
# (nasa/fprime issue 6725)
cp "${build}/bin/PrmDb.dat" "${root}/seqSched.tbl" "${wasm}/startup.wasm" "${out}/flight/"

# The ground of the run, as the deployment directory lays it out
cp -r "${deployment}/soak" "${deployment}/link" "${deployment}/yamcs" "${out}/ground/"
cp -r "${deployment}/test/ops" "${out}/ground/test/"
mkdir "${out}/ground/seq"
(cd "${deployment}/seq" && tar cf - --exclude=./target .) | (cd "${out}/ground/seq" && tar xf -)
sed 's#^\( *dictionary:\).*#\1 dict/OperationalDeploymentTopologyDictionary.json#' \
    "${deployment}/fprime-gds.yml" > "${out}/ground/fprime-gds.yml"
grep -q 'dictionary: dict/OperationalDeploymentTopologyDictionary.json' "${out}/ground/fprime-gds.yml"

# The Python environment of the run: the pins of the framework and of the link emulator, and the ground package
cp -r "${root}/ground" "${out}/ground-package"
rm -rf "${out}/ground-package/tests" "${out}/ground-package/build" "${out}"/ground-package/src/*.egg-info
cp "${root}/lib/fprime/requirements.txt" "${out}/fprime-requirements.txt"
{
    echo "-r fprime-requirements.txt"
    grep '^fprime-link-emulator' "${root}/requirements.txt"
    echo "./ground-package"
} > "${out}/requirements.txt"
echo "assemble: $(git -C "${root}" rev-parse HEAD 2>/dev/null || echo unknown)" > "${out}/ground/soak/built-from.txt"
find "${out}" -maxdepth 2 | sort
