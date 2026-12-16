# Operational::BootCounter

Counts the starts of the software, so that the ground can see a restart in realtime telemetry at its next
contact. It does not depend on a stored product, an event queued across a closed link, or a FATAL being
recorded before the process ends.

## Behavior

`configure(fileName)` is called once at start-up, before the rate groups run. It reads the stored count,
adds one, and stores the result. The file is not read or written again: the count is held in memory, and
`run` reports it.

| File at start-up | Count | `Status` | Event at the first `run` |
| --- | --- | --- | --- |
| Valid, holds N | N + 1 (1 after the maximum) | `OK` | `BootCounted` |
| Missing | 1 | `NEW_FILE` | `BootCounted` |
| Unreadable, short, or failing its check | 1 | `INVALID_FILE` | `BootCountNotStored` (warning high) |
| Any, but the new count cannot be stored | as above | `STORE_FAILED` | `BootCountNotStored` (warning high) |
| `configure` not called | 0 | `NOT_COUNTED` | `BootCountNotStored` (warning high) |

The file is 8 bytes: the count as a big-endian `U32`, then its bitwise complement. The new count is written
to `<fileName>.tmp` and moved over the file, so a restart during the write leaves the old file or the new
one.

The ground detects a restart as any change of `BootCount` between two contacts. A count that fell back to 1,
or a status other than `OK`, means the file was lost; a repeated count with `STORE_FAILED` cannot be told
from no restart by the count alone, and the status says so.

## Events and telemetry

| Kind | Name | Meaning |
| --- | --- | --- |
| Event | `BootCounted(count, status)` | The start was counted and stored |
| Event | `BootCountNotStored(count, status)` | The stored count was invalid, or the new count was not stored |
| Telemetry | `BootCount` | Starts counted, this one included; written at each `run` |
| Telemetry | `Status` | Result of counting this start; written at each `run` |

## Requirements

| Requirement | Description | Verification |
| --- | --- | --- |
| BC-001 | The component shall add one to the count stored in its file at each start, and store the result | Unit test, bench restart |
| BC-002 | The component shall read and write its file only at start-up | Unit test |
| BC-003 | The component shall report the count and the result of counting in telemetry at each `run` | Unit test, integration test |
| BC-004 | The component shall report a missing file as a count of 1, and an invalid file as a count of 1 with a warning | Unit test |
| BC-005 | The component shall report with a warning a count that it could not store | Unit test |
| BC-006 | The component shall never report a count of 0 after counting a start | Unit test |
