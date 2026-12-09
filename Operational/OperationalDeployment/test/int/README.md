# Integration tests of OperationalDeployment

The tests run against a running deployment through the F´ GDS (TCP, CCSDS TM/TC framing):

```shell
cd Operational/OperationalDeployment
(cd seq && fprime-wasm build)          # checkout.wasm and wait.wasm, which the sequence tests run
fprime-gds &                           # reads fprime-gds.yml
pytest test/int --dictionary <OperationalDeploymentTopologyDictionary.json>
```

| Variable | Meaning | Default |
| --- | --- | --- |
| `OPERATIONAL_HARDWARE` | `1` on a Raspberry Pi with the camera, BMP280, MPU IMU and GPS attached: runs the hardware tests | unset: hardware tests are skipped |
| `OPERATIONAL_WASM` | Path of `checkout.wasm` as the flight software sees it, 40 characters at most (`FW_CMD_STRING_MAX_SIZE`) | `checkout.wasm`: copy `seq/target/wasm32v1-none/release/checkout.wasm` to the working directory of the flight software |

| `OPERATIONAL_WAIT_WASM` | Path of `wait.wasm`, as above | `wait.wasm`: copy it likewise |

The F´ GDS has no CFDP entity, so the file uplink and the downlink of data products are tested through
YAMCS (see the project README).
