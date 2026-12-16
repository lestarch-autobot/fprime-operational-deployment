# Integration tests of OperationalDeployment

The tests run against a running deployment through the F´ GDS (TCP, CCSDS TM/TC framing) and the link
emulator of the standard run:

```shell
cd Operational/OperationalDeployment
(cd seq && fprime-wasm build)          # checkout.wasm and wait.wasm, which the sequence tests run
cp seq/target/wasm32v1-none/release/*.wasm ../../build-artifacts/Linux/Operational_OperationalDeployment/bin/
fprime-gds -c fprime-gds-native.yml --gui none &   # GDS, link emulator and the native deployment
pytest test/int --dictionary <OperationalDeploymentTopologyDictionary.json>
```

On a Raspberry Pi, start the GDS with `fprime-gds --gui none` (`fprime-gds.yml`: no deployment, the emulator
listens on port 50001 of every address) and start the deployment against it.

| Variable | Meaning | Default |
| --- | --- | --- |
| `OPERATIONAL_HARDWARE` | `1` on a Raspberry Pi with the camera, BMP280, MPU IMU and GPS attached: runs the hardware tests | unset: hardware tests are skipped |
| `OPERATIONAL_WASM` | Path of `checkout.wasm` as the flight software sees it | `checkout.wasm`: copy `seq/target/wasm32v1-none/release/checkout.wasm` to the working directory of the flight software |
| `OPERATIONAL_MORNING_WASM` | Path of a `morning.wasm` written for this run by `test/int/compressed_pass.sh <directory>` just before `pytest` (one pass 2 minutes from then); also copy `pass_start.wasm`, `pass_end.wasm`, `burst.wasm` and `timelapse.wasm` | unset: the pass test is skipped |
| `OPERATIONAL_WAIT_WASM` | Path of `wait.wasm`, as above | `wait.wasm`: copy it likewise |

The F´ GDS has no CFDP entity, so the file uplink and the downlink of data products are tested through
YAMCS (see the project README).
