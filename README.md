# F´ Operational Deployment

A reference F´ deployment for a Raspberry Pi, extended from
[fprime-soak-test-reference](https://github.com/fprime-community/fprime-soak-test-reference). It is meant to
be run for long periods against a ground system and exercises:

| Capability | Provided by |
| --- | --- |
| WebAssembly sequences | `Svc.SeqDispatcher` (`Operational.seqDispatcher`) over a pool of two `Svc.WasmSequencer` (`wasmSeq1`, `wasmSeq2`), and a third (`schedulerSeq`) outside the pool; sequences in `Operational/OperationalDeployment/seq` |
| Telemetry | `Svc.TlmPacketizer` (`CdhCore.tlmSend`), packets in [`OperationalPackets.fppi`](Operational/OperationalDeployment/Top/OperationalPackets.fppi) |
| Camera, IMU, barometer, GPS | `RpiCamera`, `MpuImu`, `Bmp280` and `NmeaGps` subtopologies of [fprime-sensors](https://github.com/fprime-community/fprime-sensors) (`lib/fprime-sensors`) |
| Data products | `DataProducts.Subtopology`; producers are the camera, `Operational.sensorDataProducer` ([SDD](Operational/Components/SensorDataProducer/docs/sdd.md)) and `Operational.comLoggerDp` |
| Data product compression | `DpCompression.Subtopology` (zlib deflate), requested by the containers of `Operational.sensorDataProducer` |
| Recording of downlinked packets | `Svc.ComLoggerDp` (`Operational.comLoggerDp`), fed by splitters on the event and telemetry packets |
| File transfer | `FileHandlingCfdp.Subtopology` (CFDP class 1 and 2); `DpCatalog` downlinks products through it |
| Communication | `Drv.TcpClient` + `Svc.ComStub` + `ComCcsds.FramingSubtopology` (CCSDS TM frames down, TC frames up) |
| Link | [fprime-link-emulator](https://github.com/lestarch-autobot/fprime-link-emulator) between the deployment and the ground, configured full width and lossless |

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

Data product compression needs zlib (`zlib1g-dev`). Without it F´ leaves the subtopology out and the build stops at
`symbol DpCompression is not defined`.

Cross-compiled for the Pi, as the
[RpiCameraManager SDD](lib/fprime-sensors/fprime-sensors/RpiCamera/Components/RpiCameraManager/docs/sdd.md)
describes: the F´ aarch64 toolchain, plus a directory holding the unpacked `libcamera-dev` and
`libjpeg62-turbo-dev` packages (and the libraries they link) of the target, plus a directory holding the
unpacked arm64 `zlib1g-dev` package:

```shell
export AARCH64_SYSROOT=<F Prime Raspberry Pi sysroot>
export RPICAMERA_SYSROOT=<directory with libcamera and libjpeg of the target>
export ZLIB_SYSROOT=<directory with zlib of the target>
./xbuild.sh
```

`xbuild.sh` sets `RPICAMERA_BACKEND=LIBCAMERA`, so the build fails when the camera libraries are not found.
The binary is `build-artifacts/aarch64-clang-linux/Operational_OperationalDeployment/bin/Operational_OperationalDeployment`.

## Running

The standard run puts the link emulator between the deployment and the ground:

```shell
# On the ground host: --flight is where the deployment connects, --ground is the GDS or the comm bridge
fprime-link-emulator -c Operational/OperationalDeployment/link/link-emulator.yml \
    --flight listen:<address>:<emulator port> --ground connect:<ground address>:<ground TCP port> \
    --dictionary <dictionary>
# On the Pi
./Operational_OperationalDeployment -a <emulator address> -p <emulator port>
```

[`link-emulator.yml`](Operational/OperationalDeployment/link/link-emulator.yml) sets no rate limit, delay,
loss, corruption or com window, so the emulator forwards every frame and counts it by packet type
(`fprime-link-emulator-ctl status`). Its control channel has no authentication: keep it on loopback.

The process connects as a TCP client. Files commanded from the ground and the parameter database
are confined to its working directory. The build writes the parameter database `PrmDb.dat` beside the
binary from `Operational/project/config/PrmDb.json`; run the process in a directory that holds it.

CFDP channel 0 carries all transfers with the ground. Channel 1 shares its downlink queue and receives no
uplinked PDUs, so use it for class 1 downlink only.

`PrmDb.json` sets `rx_dir` of both channels to `uplink`, a directory the deployment creates in its working
directory at start-up. The destination of an uplink is relative to it: `<name>` is stored as `uplink/<name>`,
and CFDP rejects an absolute destination or one that leaves the directory (`RxDestPathRejected`). The
compiled-in `rx_dir` of `CfdpManager` is empty and accepts any destination, so without `PrmDb.dat` CFDP
uplink is not confined; the process prints a warning at start-up in that case.

The project raises `FW_CMD_STRING_MAX_SIZE` from 40 to 200 (`FpConstants.fpp`). With the default, a command
with a longer string argument fails with `FORMAT_ERROR`, which includes `cfdpManager.SendFile` of a data
product (`DpCat/Dp_<id>_<seconds>_<microseconds>.fdp` is 42 characters).

### Sequences

`Operational.seqDispatcher.RUN` gives a sequence file to the first free sequencer of `wasmSeq1` and
`wasmSeq2`, and reports `NoAvailableSequencers` when both are running. `Operational.schedulerSeq` is not in
that pool: it is reserved for the sequence scheduler of phase I-b, so that a scheduled sequence never waits
for an operator sequence. Until the scheduler exists nothing starts it except its own `RUN` command.

### Telemetry

Channels are downlinked in the packets of `OperationalPackets.fppi`: group 1 housekeeping, group 2 resources
and data products, group 3 versions. The packetizer starts at level 3, so every group is sent; a packet is
sent when one of its channels has changed. The version packets are written once at start-up, before the link
is up: `CdhCore.tlmSend.SEND_PKT` sends one again. The CFDP parameter channel `PRM_CHANNEL_CONFIG` (1648
bytes) does not fit a packet and is omitted.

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
`Operational.seqDispatcher.RUN` and the sequencers' `RUN` and `LOAD`.

`Operational/project/config/CommandDispatcherImplCfg.hpp` raises the opcode table of the command dispatcher
from 150 to 256 entries: the deployment registers 197 commands, 20 of them per sequencer.

## Phases

Phase I is this deployment. Phase I-b adds the sequence scheduler that owns `schedulerSeq`. Phase II (SDLS
link security, flight software update, fault protection) is tracked in the issues of this repository. The
Raspberry Pi has no watchdog component in the deployment yet.

## Known behavior

`ComCcsds.apidManager` keeps one sequence count per APID, shared by the framer (downlink) and the deframer
(uplink). During a CFDP class 2 transfer the ground uplinks PDUs on the file APID while the deployment
downlinks on it, so the deployment reports `ComCcsds.apidManager.UnexpectedSequenceCount` (WARNING_LO). The
transfers still complete and the product checksums pass.
