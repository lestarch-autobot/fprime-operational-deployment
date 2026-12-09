# Integration tests of OperationalDeployment

The tests run against a running deployment through the F´ GDS (TCP, CCSDS TM/TC framing) and the link
emulator of the standard run:

```shell
cd Operational/OperationalDeployment
(cd seq && fprime-wasm build)          # checkout.wasm and wait.wasm, which the sequence tests run
cp seq/target/wasm32v1-none/release/*.wasm ../../build-artifacts/Linux/Operational_OperationalDeployment/bin/
fprime-gds --gui none &                # reads fprime-gds.yml: GDS, link emulator and the native deployment
pytest test/int --dictionary <OperationalDeploymentTopologyDictionary.json>
```

On a Raspberry Pi, start the GDS with `--no-app --app=` (`--app=` clears the path set in `fprime-gds.yml`), give the emulator an address the Pi can reach
(`--link-emulator-flight listen:<address>:50001`) and start the deployment against it.

| Variable | Meaning | Default |
| --- | --- | --- |
| `OPERATIONAL_HARDWARE` | `1` on a Raspberry Pi with the camera, BMP280, MPU IMU and GPS attached: runs the hardware tests | unset: hardware tests are skipped |
| `OPERATIONAL_WASM` | Path of `checkout.wasm` as the flight software sees it | `checkout.wasm`: copy `seq/target/wasm32v1-none/release/checkout.wasm` to the working directory of the flight software |
| `OPERATIONAL_WAIT_WASM` | Path of `wait.wasm`, as above | `wait.wasm`: copy it likewise |

The F´ GDS has no CFDP entity, so the file uplink and the downlink of data products are tested through
YAMCS (see the project README).
