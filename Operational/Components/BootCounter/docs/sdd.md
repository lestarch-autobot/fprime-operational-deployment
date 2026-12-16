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
| Read, but not 8 bytes or failing its check | 1 | `INVALID_FILE` | `BootCountNotStored` (warning high) |
| Present, but it cannot be opened or read | 0 (not known) | `READ_FAILED` | `BootCountNotStored` (warning high) |
| Any of the first three, but the new count cannot be stored | as above | `STORE_FAILED` | `BootCountNotStored` (warning high) |
| `configure` not called | 0 | `NOT_COUNTED` | `BootCountNotStored` (warning high) |

A file that cannot be read is left as it is: it may hold a good count, so nothing is written over it, and
the count of this start is reported as 0. `STORE_FAILED` replaces the status of the read; with it a count of
1 means the file was missing or invalid as well.

The file is 8 bytes: the count as a big-endian `U32`, then its bitwise complement. The new count is written
to `<fileName>.tmp`, flushed, and moved over the file, so a restart of the software during the write leaves
the old file or the new one. The directory is not synchronized (`Os` has no call for it): after a loss of
power within seconds of a start the old file may return, and the next start then repeats a count.

`StartTime` is the time of the first `run` after the start, in seconds. It does not depend on the file, so
it differs between two starts even when the count could not be stored or read.

The ground detects a restart as a change of `BootCount` or of `StartTime` between two contacts; it compares
both. A count that fell back to 1, or a status other than `OK`, means the file was lost. With `STORE_FAILED`
or `READ_FAILED` the count repeats at each start, and only `StartTime` shows the restart. `StartTime` alone
is not enough either: it follows the clock, which may be set.

`READ_FAILED` does not repair itself: the file is never rewritten while it cannot be read. If it persists
over several starts, the operator removes the file, and the count starts again at 1.

## Events and telemetry

| Kind | Name | Meaning |
| --- | --- | --- |
| Event | `BootCounted(count, status)` | The start was counted and stored |
| Event | `BootCountNotStored(count, status)` | The stored count was invalid or not read, or the new count was not stored |
| Telemetry | `BootCount` | Starts counted, this one included; written at each `run` |
| Telemetry | `Status` | Result of counting this start; written at each `run` |
| Telemetry | `StartTime` | Seconds of the time at the first `run` of this start; written at each `run` |

## Requirements

| Requirement | Description | Verification |
| --- | --- | --- |
| BC-001 | The component shall add one to the count stored in its file at each start, and store the result | Unit test, bench restart |
| BC-002 | The component shall read and write its file only at start-up | Unit test |
| BC-003 | The component shall report the count and the result of counting in telemetry at each `run` | Unit test, integration test |
| BC-004 | The component shall report a missing file as a count of 1, and an invalid file as a count of 1 with a warning | Unit test |
| BC-005 | The component shall report with a warning a count that it could not store, and leave the stored file as it was | Unit test |
| BC-006 | The component shall report a count of 0 only when the start was not counted (`NOT_COUNTED`, `READ_FAILED`) | Unit test |
| BC-007 | The component shall report with a warning and a count of 0 a file that exists and cannot be read, and shall not write it | Unit test |
| BC-008 | The component shall report in telemetry the time of its first `run`, whatever the state of the file | Unit test, integration test |
