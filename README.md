# F´ Operational Deployment

A reference F´ deployment for a Raspberry Pi, extended from
[fprime-soak-test-reference](https://github.com/fprime-community/fprime-soak-test-reference). It is meant to
be run for long periods against a ground system and exercises:

| Capability | Provided by |
| --- | --- |
| WebAssembly sequences | `Svc.SeqDispatcher` (`Operational.seqDispatcher`) over a pool of two `Svc.WasmSequencer` (`wasmSeq1`, `wasmSeq2`); `Svc.SeqScheduler` (`Operational.seqScheduler`) running the start-up and pass sequences on a third (`schedulerSeq`) and a second scheduler (`collectScheduler`) running the collection runs on a fourth (`collectSeq`), both outside the pool; sequences in `Operational/OperationalDeployment/seq` |
| Telemetry | `Svc.TlmPacketizer` (`CdhCore.tlmSend`), packets in [`OperationalPackets.fppi`](Operational/OperationalDeployment/Top/OperationalPackets.fppi) |
| Camera, IMU, barometer, GPS | `RpiCamera`, `MpuImu`, `Bmp280` and `NmeaGps` subtopologies of [fprime-sensors](https://github.com/fprime-community/fprime-sensors) (`lib/fprime-sensors`) |
| Data products | `DataProducts.Subtopology`; producers are the camera, `Operational.sensorDataProducer` ([SDD](Operational/Components/SensorDataProducer/docs/sdd.md)) and the two recorders `Operational.eventLoggerDp` and `Operational.tlmLoggerDp` |
| Data product compression | `DpCompression.Subtopology` (zlib deflate), requested by the containers of `Operational.sensorDataProducer` |
| Recording of packets | Two `Svc.ComLoggerDp`: `Operational.eventLoggerDp`, fed by a splitter on the event packets, and `Operational.tlmLoggerDp`, fed by the recorded section of `CdhCore.tlmSend`. Separate products, so that each has its own downlink priority |
| File transfer | `FileHandlingCfdp.Subtopology` (CFDP class 1 and 2); `DpCatalog` downlinks products through it |
| Communication | `Drv.TcpClient` + `Operational.GatedComStub` (a fork of `Svc.ComStub` with a commanded link state) + `ComCcsds.FramingSubtopology` (CCSDS TM frames down, TC frames up) |
| Link | [fprime-link-emulator](https://github.com/lestarch-autobot/fprime-link-emulator) between the deployment and the ground: a lunar link profile on hardware, full width and lossless for the native run |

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
pip install ./ground               # ground tooling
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

The standard run puts the link emulator between the deployment and the ground, and the launch file selects
the link profile (`link-emulator-config`). The emulator counts every frame by packet type
(`fprime-link-emulator-ctl status`). Its control channel has no authentication: keep it on loopback.

| Profile | Used by | Uplink | Downlink | Delay, each way | Loss |
| --- | --- | --- | --- | --- | --- |
| [`moon.yml`](Operational/OperationalDeployment/link/moon.yml) | `fprime-gds.yml`, the run on hardware | 4 kbit/s | 256 kbit/s | 1.2 s | Seeded bursts: about 2 % of the downlink frames (1 to 8 frames per burst), about 1 % of the uplink |
| [`link-emulator.yml`](Operational/OperationalDeployment/link/link-emulator.yml) | `fprime-gds-native.yml`, the native run | no limit | no limit | none | none |

The loss of `moon.yml` is worse than a real coded link, on purpose, so that CFDP recovery runs in most
transfers. A command lost on the uplink is not sent again. `PrmDb.json` holds the flight side of the profile: 24
CFDP PDUs per second for each channel, three quarters of the 31 frames per second of the downlink when one
channel sends at a time (two sending together exceed it), and an `ack_timer` of 10 s
for the 2.4 s round trip. The ground side of the profile is the YAMCS configuration in
[`yamcs`](Operational/OperationalDeployment/yamcs/README.md), a copy of the one fprime-yamcs ships with the
CFDP pace and timers of this link: with the shipped values a 60 kB uplink fails. A profile, `PrmDb.json` and
that configuration are changed together: nothing detects a mismatch.

```text
deployment --tcp--> fprime-link-emulator --tcp--> fprime-gds, or fprime-comm-bridge --udp--> YAMCS
```

| Ground | Command | What starts the emulator |
| --- | --- | --- |
| F´ GDS, native build | `fprime-gds -c fprime-gds-native.yml` in `Operational/OperationalDeployment` | The GDS plugin of fprime-link-emulator, configured in [`fprime-gds-native.yml`](Operational/OperationalDeployment/fprime-gds-native.yml); the GDS also starts the deployment against it |
| YAMCS, deployment on hardware | `fprime-yamcs` in `Operational/OperationalDeployment` | The same plugin, configured in [`fprime-gds.yml`](Operational/OperationalDeployment/fprime-gds.yml); `fprime-yamcs` also starts YAMCS and `fprime-comm-bridge`, and no deployment |
| YAMCS, native build | `fprime-yamcs -c fprime-gds-native.yml` in `Operational/OperationalDeployment` | The same plugin, configured in `fprime-gds-native.yml`; `fprime-yamcs` also starts the deployment against it |

On the Pi, from a directory that holds the binary and `PrmDb.dat`:

```shell
./Operational_OperationalDeployment -a <emulator address> -p <emulator port>
```

`fprime-gds.yml` names the dictionary of the cross-compiled build
(`build-artifacts/aarch64-clang-linux/Operational_OperationalDeployment/dict/OperationalDeploymentTopologyDictionary.json`).
On a ground host that did not build the deployment, copy the dictionary to that path of its clone.

`fprime-gds -c fprime-gds-native.yml --disable-link-emulator --ip-port 50001` runs the native deployment without the emulator.

One deployment is one test. A run starts with an empty YAMCS archive and an empty `DpCat` on board, so that
its record holds that run only: give each run its own `--yamcs-data-dir` and keep the directory of the
previous run rather than deleting it.

The project raises `FW_CMD_STRING_MAX_SIZE` from 40 to 200 (`FpConstants.fpp`). With the default, a command
with a longer string argument fails with `FORMAT_ERROR`, which includes `cfdpManager.SendFile` of a data
product (`DpCat/Dp_<id>_<seconds>_<microseconds>.fdp` is 42 characters).

### Restart detection

`Operational.bootCounter` (`Operational.BootCounter`, [SDD](Operational/Components/BootCounter/docs/sdd.md))
counts the starts of the software in `bootCount.dat`. The file is read, incremented and written once at
start-up; the count is then held in memory and sent as `BootCount` and `Status` in the realtime `Liveness`
packet, with `StartTime`, the time of the first report after the start. A restart shows at the next contact
as a changed `BootCount`, or as a changed `StartTime` when the file could not be read or written. The
operator compares them with the last contact: the ground tool does not. This does not depend on a
stored product, on start-up events surviving the drop-oldest queue of a long closed period, or on a FATAL
being recorded: a FATAL ends the process 1 s later and may never reach a product, and a ground that ignores a
reused CFDP transaction number (issue 10) would not receive that product anyway.

### Downlink gate

`Operational.comStub` (`Operational.GatedComStub`, [SDD](Operational/Components/GatedComStub/docs/sdd.md)) sits
just before the TCP driver, where a radio would be, and has a commanded link state. Closed, it refuses each
frame and reports `FAILURE`, as a radio with no link: nothing goes down, `ComQueue` queues events (200) and
telemetry (500), and a full queue drops its oldest packet (`ComCcsdsConfig.QueueDropOldest`). Opened, it
reports `SUCCESS` and the queues drain. The uplink is passed in both states, so `SET_LINK` is accepted while
closed; its response and every other packet wait for the opening.

```text
Operational.comStub.SET_LINK OPEN      # or CLOSED
```

The link is **closed at start-up** (parameter `START_LINK`, default `CLOSED`): no telemetry is seen on the
ground until `SET_LINK OPEN` is sent or a scheduled sequence sends it. The packets of the frame refused at a
closing are lost (`Svc.ComAggregator` discards a failed frame); on the bench that frame held `LinkClosed` and
the response to `SET_LINK CLOSED`, so neither arrives in realtime. Events are recorded ahead of the queue, so `LinkClosed` and the
`OpCodeCompleted` of the command are in the event data product and come down with the catalog.

### Sequences

`Operational.seqDispatcher.RUN` gives a sequence file to the first free sequencer of `wasmSeq1` and
`wasmSeq2`, and reports `NoAvailableSequencers` when both are running. `Operational.schedulerSeq` is not in
that pool: it belongs to the sequence scheduler, so that a scheduled sequence never waits for an operator
sequence.

`Operational.seqScheduler` (`Svc.SeqScheduler`, [SDD](lib/fprime/Svc/SeqScheduler/docs/sdd.md)) runs sequence
files on `schedulerSeq` at the times of a table of 64 rows, checked once a second by the 1 Hz rate group. At
start it loads `seqSched.tbl` from the working directory (the parameter `TABLE_FILE` names another file); a
missing file leaves an empty table that `SET_ROW` fills. A table file is written on the ground from a JSON
list of rows:

```shell
python3 lib/fprime/Svc/SeqScheduler/scripts/seq_schedule_table.py \
    --dictionary <OperationalDeploymentTopologyDictionary.json> rows.json seqSched.tbl
```

[`seq/seqSched.json`](Operational/OperationalDeployment/seq/seqSched.json) is the table of this deployment. Its
first row runs `startup.wasm` 5 s after start: the sequence commands `DataProducts.dpCat.BUILD_CATALOG`, so the
catalog is loaded with no command from the ground. Copy `seqSched.tbl` and `startup.wasm` to the working
directory of the flight software. Rows at a time of day (`ABSOLUTE`) are added for the days of a run: the
scheduler has no daily repeat.

`DUMP_TABLE` writes the table as a data product. `schedulerSeq.RUN` still works; a sequence started that way
is not known to the scheduler, whose next row then meets a busy sequencer.

Both pool sequencers keep their own commands (`wasmSeq1.RUN`, ...). The dispatcher is told of a sequence
started that way: it reports `UnexpectedSequenceStarted` (WARNING_LO) and counts the sequencer as busy until
the sequence ends.

### Passes and collection runs

The link is open only during passes, and flight software is told of them a few days ahead:

| Step | Who | What |
| --- | --- | --- |
| Pass plan | `fprime-link-emulator-plan` | Each day a morning pass (about 10 min), 0 to 3 short passes (15 to 30 min) and an evening pass (60 to 90 min), at seeded random times. The emulator loads the plan as its schedule and discards everything outside a pass |
| Morning sequence | `fprime-operational-ground plan-morning` | Reads the same plan and writes `seq/src/bin/morning.rs`: one `SET_ROW` for each row of the next 3 days, then `SAVE_TABLE` of both schedulers |
| Upload and run | the operator, in the morning pass | Uplinks `morning.wasm` by CFDP class 2, then commands `seqDispatcher.RUN` |
| Pass start | `seqScheduler`, 5 s after the pass starts | `pass_open.wasm` (morning: `SET_LINK OPEN` only) or `pass_start.wasm` (`SET_LINK OPEN`, then `START_XMIT_CATALOG`) |
| Pass end | `seqScheduler`, 15 s before the pass ends | `pass_end.wasm`, in this order: `SET_LINK CLOSED` (the radio), `STOP_XMIT_CATALOG`, `SetChannelFlow FROZEN` on both CFDP channels, `FLUSH_ALL_QUEUES`. Every step runs even when one before it fails. `pass_open.wasm` and `pass_start.wasm` thaw CFDP after opening the link |
| Burst (`--bursts`) | `seqScheduler`, 120 s into the evening pass, and midway between the morning pass and the next | `burst.wasm`: `dpBurst.BURST(10, 4096, 20)`, 10 products written together while the catalog is sent, and while the link is closed ([SDD](Operational/Components/DpBurst/docs/sdd.md)) |
| Collection run | `collectScheduler`, at `--collect-at` | `timelapse.wasm` on `collectSeq`, which it holds for 8 hours; the passes run on `schedulerSeq` meanwhile |

```shell
fprime-link-emulator-plan --start 2026-12-16 --days 4 --seed 1 --timezone America/Los_Angeles -o pass-plan.yaml
fprime-link-emulator-ctl schedule load pass-plan.yaml       # or --schedule at the start of the emulator

# each morning, in Operational/OperationalDeployment
fprime-operational-ground plan-morning --plan pass-plan.yaml --day 2026-12-16 --collect-at 09:00 \
    -o seq/src/bin/morning.rs
(cd seq && fprime-wasm build)
fprime-operational-ground uplink seq/target/wasm32v1-none/release/morning.wasm morning.wasm --reliable
fprime-operational-ground cmd Operational.seqDispatcher.RUN fileName=uplink/morning.wasm block=NO_BLOCK
```

The tables are `seqScheduler` (64 rows: row 0 is the start-up row, then up to 10 rows a day, 12 with `--bursts`) and
`collectScheduler` (16 rows, `collectSched.tbl`). `pass_open.wasm`, `pass_start.wasm`, `pass_end.wasm`,
`burst.wasm` and `timelapse.wasm` are in the working directory of the flight software.

**Flight rule: every morning sequence ends with `SAVE_TABLE` of each scheduler it wrote.** `SET_ROW` changes
the table in memory only; without the save a restart loses every pass and the link stays closed.

What the base does not provide, and what is done instead:

| Wanted | Missing | Done instead |
| --- | --- | --- |
| The sequence finds the next free row, and the table is a circular buffer on board | Nothing tells a sequence which rows are free, and no command adds a row without an index ([issue 7](https://github.com/lestarch-autobot/fprime-operational-deployment/issues/7)) | The ground keeps a copy of both tables (`ops-tables.json`) and writes each row index into the sequence: an empty row first, else the row whose time passed longest ago. A row still to come is never taken. Nothing compares the copy with the table on board: `DUMP_TABLE` writes the table as a product for the operator to compare. Rows no longer planned are disabled in each sequence until their time passes or their row is reused. Planning fewer `--days` than before does not withdraw the later days |
| The morning sequence runs when its upload completes | `CfdpManager` does not announce a received file, so `Svc.FileDispatcher` cannot be used ([issue 8](https://github.com/lestarch-autobot/fprime-operational-deployment/issues/8)) | The operator sends `seqDispatcher.RUN` after the uplink |
| The catalog keeps sending what is written during a pass, and stops for good at its end | `STOP_XMIT_CATALOG` does not clear `remainActive`: the next product written restarts the catalog into the closed link, and the next `pass_start` then fails ([issue 9](https://github.com/lestarch-autobot/fprime-operational-deployment/issues/9)) | `pass_start` starts the catalog with `remainActive` false: a product written after the catalog finishes waits for the next pass |
| The end sequence waits until the catalog is idle | `STOP_XMIT_CATALOG` returns before the file in flight ends, and no channel reports idle | Nothing waits: the radio is closed first and the file in flight is cut. CFDP class 2 is relied on to finish it in the next pass |
| `pass_start` sends the catalog whatever happened at start-up | `DpCatalog` cannot load its catalog at initialization ([nasa/fprime issue 6563](https://github.com/nasa/fprime/issues/6563)); without a build `START_XMIT_CATALOG` fails (`XmitUnbuiltCatalog`), `pass_start` ends in `SequencePanic` with the link open, and products written meanwhile are refused (`NotLoaded`) | Row 0 of `seqSched.tbl` runs `startup.wasm`. If that table or sequence is missing, no stored data comes down until `BUILD_CATALOG` and `START_XMIT_CATALOG` are sent from the ground |
| `CfdpManager` is stopped between passes | It has no stop command; cancelling the transaction fails the file and halts the catalog | Both channels are frozen (`SetChannelFlow FROZEN`): no timer runs and nothing is sent until `pass_start` thaws them. The ground keeps its own timers and may abandon the transfer meanwhile |
| The downlink queues are empty and stay empty between passes | `ComQueue` has no stop or hold: `FLUSH_ALL_QUEUES` discards what is queued once (file buffers go back to CFDP), and events and telemetry queue again at once ([issue 12](https://github.com/lestarch-autobot/fprime-operational-deployment/issues/12)) | One flush at the end of the pass. The realtime packets discarded remain in the recorded products; the queues refill, dropping the oldest, until the next pass |

- A row is found by the name of its activity, so running `plan-morning` again for the same day writes the same
  rows, and a sequence that stopped at a failed command is repaired by running it again.
- Three days are written each morning: after a missed morning pass the next two days are still on board.
- A row due less than 120 s after the sequence runs is not written (`--not-before`): the scheduler skips a row
  it finds late. On the first day, open the link and run the sequence by hand before the first pass.
- To open the link by hand after a `pass_end`, run `pass_open.wasm` (`seqDispatcher.RUN`) instead of
  `SET_LINK OPEN` alone: CFDP is still frozen, and a frozen channel completes no uplink. A restart thaws it.
- The copy on the ground is changed when the sequence is written, not when it has run on board.
- The emulator follows the plan and flight software follows the rows it was sent. If they differ, data is sent
  into a closed link and lost: the error an operations test should show.

### Health

`CdhCore.health` pings every component that has ping ports; a missed ping is reported
(`HLTH_PING_WARN`, then the FATAL `HLTH_PING_LATE`); the deployment connects no watchdog. `Svc.WasmSequencer` and `Svc.SeqDispatcher` have no ping ports at the pinned F´ revision, so the
three sequencers and the dispatcher are not pinged. A hung sequencer is still caught: its queue of 10 Hz
`checkTimers` calls overflows and asserts. A hung dispatcher is only caught when its queue overflows.

### Rate groups

`Operational/project/config/AcConstants.fpp` raises `ActiveRateGroupOutputPorts` from 10 to 16. The 10 Hz
group uses 8 ports, the 1 Hz group 11 and the 0.25 Hz group 6.

### Data product retention

Nothing deletes a data product automatically. `DataProducts.dpCat` skips a transmitted product when the
catalog is rebuilt, but the file stays on the SD card until `DataProducts.dpCat.DELETE_DP` (container id and
time tag) removes it; the command is refused for the product being transmitted. The catalog holds 4096
products (`DP_MAX_FILES`, 127 by default): beyond that `BUILD_CATALOG` reports `CatalogFull` and a new product
`DpCatalogFull`, and the product is neither catalogued nor downlinked until slots are freed and the catalog
is rebuilt. The state file of transmitted products has the same number of slots. A long run therefore has to
delete products after their downlink, from the ground or from a sequence.

### Data product priorities

`DataProducts.dpCat` downlinks the product with the lowest priority number first, and the oldest first among
equal numbers. The order is events, pictures, telemetry:

| Product | Priority | Set by |
| --- | --- | --- |
| Events (`eventLoggerDp`) | 5 | `configure` of the instance in `instances.fpp` |
| Pictures (`RpiCamera.rpiCameraManager`) | 10 | the model of the camera component |
| Sensor samples (`sensorDataProducer`) | 10 | the model of the component |
| Recorded telemetry (`tlmLoggerDp`) | 20 | `configure` of the instance in `instances.fpp` |

Both recorders record from start-up, 100 packets per container. `StartComDp` and `UpdatePriority` change the
priority until the next restart only: `Svc.ComLoggerDp` has no parameter for it.

`dpCat` holds 4096 products (`DP_MAX_FILES` in
[`DpCatalogCfg.hpp`](Operational/project/config/DpCatalogCfg.hpp), 127 by default); a product keeps its slot
after it is sent, until it is deleted. A product written before `BUILD_CATALOG` is not added to the catalog
until the next build. The start-up row of the sequence scheduler builds it (see Sequences).

### Telemetry

Channels are sent in the packets of `OperationalPackets.fppi`, in three groups. `CdhCore.tlmSend` has two
sections: realtime goes to the downlink queue, recorded goes to `tlmLoggerDp`. The rates at start-up are the
constant `TELEMETRY_SECTION_DEFAULTS` of
[`TlmPacketizerCfg.fpp`](Operational/project/config/TlmPacketizerCfg.fpp), which is also the default of
parameter `SECTION_CONFIGS`; the packetizer runs at 1 Hz. "On change" below means that a channel of the packet
was written since the last send, whether or not its value differs; several channels are written every second,
so most health and operations packets are sent at their shortest interval. `tlmLoggerDp` records the recorded
section from start-up.

| Group | Content | Realtime | Recorded |
| --- | --- | --- | --- |
| 1 health | Error counts, buffer and queue allocations, rate group times, liveness | On change, and every 60 s without a change | On change, 10 s apart or more, and every 60 s without a change |
| 2 operations | Sequencing, scheduler, CFDP, data products, BMP280 | On change | On change, 20 s apart or more |
| 3 diagnostics | Versions, configuration, sequence names, IMU and GPS readings, CPU cores | Not sent | Not sent |

Diagnostics are sent on command: `CdhCore.tlmSend.SEND_PKT` sends one packet once,
`CONFIGURE_GROUP_SEND` enables the group in one section, and `SET_LEVEL 3` enables it in both (`SET_LEVEL`
sets the send state of every group in both sections). An enabled diagnostics packet is sent on change, 10 s
apart or more.
The CFDP parameter channel `PRM_CHANNEL_CONFIG` (1648
bytes) does not fit a packet and is omitted.

### Ground: F´ GDS

Both configuration files select the CCSDS framing. The GDS has no CFDP entity, so
it commands and monitors the deployment but cannot transfer files.

### Ground: YAMCS

[fprime-yamcs](https://github.com/fprime-community/fprime-yamcs) (0.3.0a2, installed by `requirements.txt`). Its launcher
starts `fprime-comm-bridge`, which ships with `fprime-gds`, to convert the TCP stream of the deployment to the
UDP links of YAMCS (`tm-frame-aggregator` framing). YAMCS provides the CFDP entity. `fprime-yamcs` after 0.2.4 configures it; for 0.2.4, which does not,
`fprime-operational-ground up` adds it (`ground/README.md`).
With it,
data products requested with `DataProducts.dpCat.BUILD_CATALOG` and `START_XMIT_CATALOG` arrive in its
`cfdpDown` bucket.

YAMCS runs without authentication or TLS: its HTTP API, which can command the deployment, listens on every
interface (port 8090). Authentication is expected from a proxy layer in front of YAMCS, not from this run
layer. Until such a proxy is the only route to the port, keep the YAMCS host on a trusted network.

### CFDP uplink confinement

`PrmDb.json` sets `rx_dir` of both CFDP channels to `uplink`: a file uplinked to `name` is stored as
`uplink/name`, and a destination that leaves that directory (`/tmp/x`, `../x`) is refused with
`cfdpManager.RxDestPathRejected`. The build writes the parameters to `PrmDb.dat` beside the binary, and the
deployment loads it from its working directory. Without that file the default of the framework applies,
which is an empty `rx_dir` that accepts any destination; the deployment prints a warning at start-up. A
class 1 uplink is unacknowledged, so YAMCS reports a refused file as `COMPLETED`: the event is the only
evidence.

`rx_keep_incomplete` of both channels is `DELETE`: an uplink that does not complete leaves no partial file
under its destination name and no temporary file in `/tmp`.

### Sequence file confinement

`DEFAULT_SEQ_BASE_DIR` ([`WasmSequencerCfg.fpp`](Operational/project/config/WasmSequencerCfg.fpp)) is `.`, so
all four sequencers take sequence files from the working directory of the flight software only: a name with
a `..` component is refused with `SequenceFilePathNotContained`, and an absolute name is read as relative to
the working directory. It is the compiled default, so it holds without `PrmDb.dat`.

CFDP channel 0 carries all transfers with the ground. Channel 1 shares its downlink queue and receives no
uplinked PDUs, so use it for class 1 downlink only.

### Ground tooling

[`ground`](ground/README.md) is the pip package `fprime-operational-ground` (`pip install ./ground`): it
starts the YAMCS run with the link emulator, sends commands, reads events and telemetry, uplinks files by
CFDP, and downloads, checks and decodes the downlinked data products, including the JPEG of a camera product.

### Conducted run and soak

`fprime-operational-ground conduct soak/context.json --config fprime-gds.yml` runs the deployment day after
day until it is stopped: it starts `fprime-yamcs` from its configuration file, keeps the pass plan three days
ahead, and runs an integration test for each pass at its time. The morning test plans, stages the pass
sequences and patches both scheduler tables; the pass test confirms that files came down correct and scans
the realtime and the recorded events. See
[`test/ops`](Operational/OperationalDeployment/test/ops/README.md).

[`soak/setup.sh`](Operational/OperationalDeployment/soak/setup.sh) installs the flight software on the flight
computer and starts the conductor as a user service; `soak/stop.sh` stops both. Three workflows wrap it on
the `soak-test` runner: `Soak Setup` (manual) starts a run, `Soak Test` (every 2 h) publishes the report of
the run and fails when a pass failed or was missed or the conductor is silent, `Soak Summary` (manual)
publishes the report only. The repeating job sends nothing: the link is closed between passes.

## Testing

| Tests | Command |
| --- | --- |
| Unit tests | `fprime-util generate --ut && fprime-util check` in `Operational/Components/SensorDataProducer` |
| Integration tests | [`Operational/OperationalDeployment/test/int`](Operational/OperationalDeployment/test/int/README.md) |
| Sequences | `fprime-wasm test` and `fprime-wasm verify` in `Operational/OperationalDeployment/seq` |
| Operations: morning and pass tests, run by the conductor | [`Operational/OperationalDeployment/test/ops`](Operational/OperationalDeployment/test/ops/README.md) |

## Sizing

`Operational/project/config/ComCcsdsConfig.fpp` raises the communication buffer counts of the framing
subtopology: a 600 kB picture is about 600 CFDP PDUs, and the defaults run out of buffers. `PrmDb.json` limits
CFDP to 24 PDUs per 1 Hz cycle (see the link profiles above).

Command string arguments hold 200 characters (`FW_CMD_STRING_MAX_SIZE`, see above), which bounds the file
names given to `Operational.seqDispatcher.RUN` and the sequencers' `RUN` and `LOAD`.

`Operational/project/config/CommandDispatcherImplCfg.hpp` raises the opcode table of the command dispatcher
from 150 to 256 entries: the deployment registers 219 commands, 20 of them per sequencer.

## Phases

Phase I is this deployment, phase I-b its sequence scheduler. Phase II (SDLS
link security, flight software update, fault protection) is tracked in the issues of this repository. The
Raspberry Pi has no watchdog component in the deployment yet.

## Known behavior

`ComCcsds.apidManager` keeps one sequence count per APID, shared by the framer (downlink) and the deframer
(uplink). During a CFDP class 2 transfer the ground uplinks PDUs on the file APID while the deployment
downlinks on it, so the deployment reports `ComCcsds.apidManager.UnexpectedSequenceCount` (WARNING_LO). The
transfers still complete and the product checksums pass.
