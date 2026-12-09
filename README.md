# F´ Operational Deployment

A reference F´ deployment for a Raspberry Pi, extended from
[fprime-soak-test-reference](https://github.com/fprime-community/fprime-soak-test-reference). It is meant to
be run for long periods against a ground system and exercises:

| Capability | Provided by |
| --- | --- |
| WebAssembly sequences | `Svc.WasmSequencer` (`Operational.wasmSeq`), sequences in `Operational/OperationalDeployment/seq` |
| Camera, IMU, barometer, GPS | `RpiCamera`, `MpuImu`, `Bmp280` and `NmeaGps` subtopologies of [fprime-sensors](https://github.com/fprime-community/fprime-sensors) (`lib/fprime-sensors`) |
| Data products | `DataProducts.Subtopology`; producers are the camera, `Operational.sensorDataProducer` ([SDD](Operational/Components/SensorDataProducer/docs/sdd.md)) and `Operational.comLoggerDp` |
| Recording of downlinked packets | `Svc.ComLoggerDp` (`Operational.comLoggerDp`), fed by splitters on the event and telemetry packets |
| File transfer | `FileHandlingCfdp.Subtopology` (CFDP class 1 and 2); `DpCatalog` downlinks products through it |
| Communication | `Drv.TcpClient` + `Svc.ComStub` + `ComCcsds.FramingSubtopology` (CCSDS TM frames down, TC frames up) |

The project and the deployment were generated with `fprime-util new --project` / `--deployment`.

## Hardware

| Device | Interface |
| --- | --- |
| Raspberry Pi camera (libcamera, e.g. IMX708) | CSI |
| MPU6050 IMU | I2C, `/dev/i2c-1`, address 0x68 |
| BMP280 | SPI, `/dev/spidev0.0` |
| NMEA GPS | UART, `/dev/ttyACM0`, 9600 baud |

The deployment starts without any of them: a missing device is reported with events.

## Building

```shell
git submodule update --init --recursive
python3 -m venv fprime-venv && . fprime-venv/bin/activate && pip install -r requirements.txt
rustup target add wasm32v1-none aarch64-unknown-linux-gnu   # WasmSequencer builds spacewasm with Rust
```

Native (camera interface is built when libcamera and libjpeg are installed, else every capture fails with
`NO_CAMERA`):

```shell
fprime-util generate && fprime-util build
```

Cross-compiled for the Pi, as the
[RpiCameraManager SDD](lib/fprime-sensors/fprime-sensors/RpiCamera/Components/RpiCameraManager/docs/sdd.md)
describes: the F´ aarch64 toolchain, plus a directory holding the unpacked `libcamera-dev` and
`libjpeg62-turbo-dev` packages (and the libraries they link) of the target:

```shell
export AARCH64_SYSROOT=<F Prime Raspberry Pi sysroot>
export RPICAMERA_SYSROOT=<directory with libcamera and libjpeg of the target>
./xbuild.sh
```

`xbuild.sh` sets `RPICAMERA_BACKEND=LIBCAMERA`, so the build fails when the camera libraries are not found.
The binary is `build-artifacts/aarch64-clang-linux/Operational_OperationalDeployment/bin/Operational_OperationalDeployment`.

## Running

```shell
./Operational_OperationalDeployment -a <ground address> -p <ground TCP port>
```

The process connects to the ground as a TCP client. Files commanded from the ground and the parameter database
are confined to its working directory. Copy a parameter database there as `PrmDb.dat` to configure CFDP
(`Operational/project/config/PrmDb.json` is the source; compile it with
`fprime-prm-write dat PrmDb.json --dictionary <dictionary>`).

CFDP channel 0 carries all transfers with the ground. Channel 1 shares its downlink queue and receives no
uplinked PDUs, so use it for class 1 downlink only.

`PrmDb.json` leaves `rx_dir` empty, so CFDP accepts any destination path for an uplinked file: the working
directory confinement covers `FileManager` and `PrmDb` only. Set `rx_dir` to confine CFDP uplink.

### Ground: F´ GDS

`Operational/OperationalDeployment/fprime-gds.yml` selects the CCSDS framing. The GDS has no CFDP entity, so
it commands and monitors the deployment but cannot transfer files.

### Ground: YAMCS

[fprime-yamcs](https://github.com/fprime-community/fprime-yamcs) (installed by `requirements.txt`). Its launcher
starts `fprime-comm-bridge`, which ships with `fprime-gds`, to convert the TCP stream of the deployment to the
UDP links of YAMCS (`tm-frame-aggregator` framing). YAMCS provides the CFDP entity:
data products requested with `DataProducts.dpCat.BUILD_CATALOG` and `START_XMIT_CATALOG` arrive in its
`cfdpDown` bucket. A camera product is decoded to a JPEG with
`lib/fprime-sensors/fprime-sensors/RpiCamera/Components/RpiCameraManager/test/int/extract_jpeg.py`.

## Testing

| Tests | Command |
| --- | --- |
| Unit tests | `fprime-util generate --ut && fprime-util check` in `Operational/Components/SensorDataProducer` |
| Integration tests | [`Operational/OperationalDeployment/test/int`](Operational/OperationalDeployment/test/int/README.md) |
| Sequences | `fprime-wasm test` and `fprime-wasm verify` in `Operational/OperationalDeployment/seq` |

## Sizing

`Operational/project/config/ComCcsdsConfig.fpp` raises the communication buffer counts of the framing
subtopology: a 600 kB picture is about 600 CFDP PDUs, and the defaults run out of buffers. `PrmDb.json` limits
CFDP to 16 PDUs per 1 Hz cycle.

Command string arguments hold 40 characters (`FW_CMD_STRING_MAX_SIZE`), which bounds the file names given to
`Operational.wasmSeq.RUN` and `LOAD`.

## Known behavior

`ComCcsds.apidManager` keeps one sequence count per APID, shared by the framer (downlink) and the deframer
(uplink). During a CFDP class 2 transfer the ground uplinks PDUs on the file APID while the deployment
downlinks on it, so the deployment reports `ComCcsds.apidManager.UnexpectedSequenceCount` (WARNING_LO). The
transfers still complete and the product checksums pass.
