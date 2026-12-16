# Operational::GatedComStub

A communication adapter (`Svc.Com`) between the framing stack and a synchronous byte stream driver, with a
commanded link state. It is a fork of `Svc.ComStub` and replaces it in this deployment, just before the TCP
driver, where a radio would be. Closed, it behaves as a radio that reports no link.

## Behavior

| Link | Frame on `dataIn` | Status reported |
| --- | --- | --- |
| Open, driver sends it | sent to the driver, returned | `SUCCESS` |
| Open, driver fails (error, or `SEND_RETRY` 10 times) | returned | `FAILURE`; a `SUCCESS` is owed |
| Closed | not sent, returned | `FAILURE`; a `SUCCESS` is owed |

An owed `SUCCESS` is reported once, as soon as the link is open and the driver is connected (the driver
reports connected on `drvConnected`, and counts as disconnected from a failed send until it reports again).
A `SUCCESS` is owed at start-up. Opening the link when no failure was reported since the last `SUCCESS`
reports nothing: the stack above (`Svc.ComAggregator`, `Svc.ComQueue`) asserts on a status it is not waiting
for.

The stack above sends one frame per `SUCCESS`. After a `FAILURE` it sends nothing, and `Svc.ComQueue` queues
until its queues are full; then each queue drops as its overflow mode says. `Svc.ComAggregator` discards the
frame that failed, so the packets of one frame are lost each time the link closes with traffic.

The uplink (`drvReceiveIn` to `dataOut`) is passed in both link states.

The asynchronous driver ports of `Svc.ComStub` are removed.

## Commands, parameters, events, telemetry

| Kind | Name | Meaning |
| --- | --- | --- |
| Command | `SET_LINK(state)` | Open or close the downlink. Its response is queued like any packet while the link is closed |
| Parameter | `START_LINK` | Link state at start-up, default `CLOSED` |
| Event | `LinkOpened(framesRefused)` | The link changed to open; frames refused while it was closed |
| Event | `LinkClosed` | The link changed to closed. With `Svc.ComAggregator` above, it is usually in the frame refused at the closing and is then not seen in the realtime downlink; a deployment that records events ahead of the queue still has it in the recording |
| Telemetry | `Link` | Link state, written at each `SET_LINK` and at start-up |
| Telemetry | `FramesRefused` | Frames refused since start-up because the link was closed |
| Telemetry | `FramesFailed` | Frames the driver failed to send since start-up |

## Requirements

| Requirement | Description | Verification |
| --- | --- | --- |
| GCS-001 | Open, the component shall send each frame to the driver and report `SUCCESS` when the driver sent it | Unit test |
| GCS-002 | Closed, the component shall send no frame to the driver, and shall return each frame and report `FAILURE` | Unit test, integration test |
| GCS-003 | The component shall report `SUCCESS` once when the link is open, the driver is connected, and a `FAILURE` was reported (or none since start-up) | Unit test, integration test |
| GCS-004 | The component shall report no `SUCCESS` that the stack above is not waiting for | Unit test (random) |
| GCS-005 | The component shall pass uplink data in both link states | Unit test |
| GCS-006 | The component shall take its link state at start-up from `START_LINK` | Unit test |
| GCS-007 | The component shall retry a send the driver answers with `SEND_RETRY`, up to 10 sends | Unit test |

## Concurrency

`dataIn` runs on the thread of the stack above, `drvConnected` on the driver thread and `SET_LINK` on the
command dispatcher thread. One mutex guards the state and the order of the statuses reported; it is held
while the driver sends.
