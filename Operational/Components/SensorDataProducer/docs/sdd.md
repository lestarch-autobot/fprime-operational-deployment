# Components::SensorDataProducer

`SensorDataProducer` records BMP280 and IMU samples as data products. It is the application component of the
App-Manager-Driver pattern: `Bmp280.BmpManager` and `MpuImu.ImuManager` push their readings to it, and it
writes selected readings into a data product container that it sends to the data product manager.

## Behavior

- Recording is off at start-up. `START_SERIALIZING` turns it on and `STOP_SERIALIZING` turns it off.
- While recording, one reading in five is kept from each input (`SAMPLE_STRIDE = 5`); the other four are dropped.
  The stride is counted separately for the BMP280 and the IMU and restarts on `START_SERIALIZING`.
- A container is requested when the first kept reading arrives. It is sized for 100 IMU records
  (`RECORD_COUNT = 100`), the larger of the two record types.
- BMP280 and IMU records share one container in arrival order. The container is sent when it holds 100 records.
- `STOP_SERIALIZING` sends a partly filled container.
- Each container is marked with processing type `PROC_TYPE_ZLIB_DEFLATE`. When processing port 0 of `DpWriter`
  is connected to a compressor (as in `OperationalDeployment`), the stored product holds
  `Svc.DpCompressProc.CompressionRecord` records in place of the records below, and `fprime-dp decode`
  decompresses them. When the port is not connected the product is written uncompressed.
- When no data product buffer is available the reading is dropped and `DpMemoryFail` is emitted once; it is
  emitted again only after a container has been obtained or recording has been restarted.

## Requirements

| Name | Description | Validation |
| --- | --- | --- |
| SDP-001 | The component shall record no data until commanded to start. | Unit test |
| SDP-002 | While recording, the component shall keep one reading in `SAMPLE_STRIDE` from each sensor input. | Unit test |
| SDP-003 | The component shall send a container when it holds `RECORD_COUNT` records. | Unit test |
| SDP-004 | The component shall send a partly filled container when commanded to stop. | Unit test |
| SDP-005 | The component shall report a failure to obtain a data product buffer once per outage. | Unit test (first failure), inspection (suppression of repeats) |
| SDP-006 | The component shall request zlib compression of each container it sends. | Unit test |

## Ports

| Kind | Name | Type | Description |
| --- | --- | --- | --- |
| sync input | `bmpDataIn` | `Bmp280.Bmp280DataOut` | BMP280 reading from `BmpManager` |
| sync input | `imuDataIn` | `MpuImu.ImuDataOut` | IMU reading from `ImuManager` |
| product get | `productGetOut` | | Requests a container buffer |
| product send | `productSendOut` | | Sends a container |

The standard command, event, telemetry and time ports are also present.

## Commands

| Name | Arguments | Description |
| --- | --- | --- |
| `START_SERIALIZING` | none | Start recording |
| `STOP_SERIALIZING` | none | Stop recording and send a partly filled container |

## Events

| Name | Severity | Description |
| --- | --- | --- |
| `DpStarted` | activity low | A container was opened |
| `DpComplete` | activity low | A container was sent; argument `records` is the number of records in it |
| `DpMemoryFail` | warning high | No data product buffer was available |
| `DpProductionStarted` | activity high | Recording was started by command |
| `DpProductionStopped` | activity high | Recording was stopped by command |

## Telemetry

| Name | Type | Description |
| --- | --- | --- |
| `DpActive` | `bool` | Recording is on. Written when a start or stop command is handled |

## Data products

Container `SensorDataContainer` (id 0, default priority 10) holds two record types:

| Record | Id | Field | Type | Unit |
| --- | --- | --- | --- | --- |
| `BmpRecord` | 0 | `timeTag` | `Fw.TimeValue` | time the reading was received |
| | | `pressure` | `F32` | Pa |
| | | `temperature` | `F32` | C |
| | | `altitude` | `F32` | m |
| `ImuRecord` | 1 | `timeTag` | `Fw.TimeValue` | time the reading was received |
| | | `temperature` | `F32` | C |
| | | `acceleration` | `FprimeSensors.GeometricVector3` | g |
| | | `rotation` | `FprimeSensors.GeometricVector3` | deg/s |
