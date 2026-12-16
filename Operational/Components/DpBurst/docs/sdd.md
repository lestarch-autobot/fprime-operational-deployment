# Operational::DpBurst

Test source of data products in bursts. On command it writes a number of products of a given size as fast
as product buffers are available, so that `DpWriter` and `DpCatalog` receive products together: while the
catalog is being sent, and while the link is closed. It carries no science; its products are fill.

## Requirements

| Requirement | Description | Verification |
| --- | --- | --- |
| DPB-001 | On `BURST(count, size, priority)` the component shall write `count` products of `size` fill bytes at catalog priority `priority` | Unit test |
| DPB-002 | The component shall refuse a count outside 1 to 64, a size outside 1 to 65536 bytes, and a burst commanded while one is being written, and write nothing for it | Unit test |
| DPB-003 | The component shall write the products of a burst as fast as product buffers are granted, and continue at the next tick when one is refused | Unit test |
| DPB-004 | The component shall give up a burst after 100 ticks in a row in which no product was written, and report how many products were written | Unit test |
| DPB-005 | Each product shall carry the number of its burst, its index in the burst and the count commanded, so that the ground can tell which products of a burst arrived | Unit test |
| DPB-006 | Products of the component shall have different time tags, since the tag is part of the name of the product file | Unit test |
| DPB-007 | On `STOP` the component shall end the burst in progress and keep the products already written | Unit test |

## Behavior

`BURST` only records the burst and returns; the products are written by `run`, on a rate group (10 Hz in
this deployment). At each tick the component requests a buffer and writes a product, again and again, until
the burst is complete or a buffer is refused. A refused buffer does not end the burst: it goes on as
`DpWriter` returns buffers. A burst larger than the buffers free (16 in this deployment) is a starvation
test: it takes every buffer at each tick, so other sources are refused meanwhile, and `DpManager` reports
each refusal as `BufferAllocationFailed` (warning high, throttled after 10). The burst is therefore as fast as
the data product chain allows, and `BurstComplete` reports the ticks it took and how many of them ended for
want of a buffer.

A product holds one `Header` record (burst, index, count) and the fill as `Fill` records of up to 256 bytes
(the values 0 to 255 repeating). The buffer requested is exactly the size of the product.

If the clock has not advanced since the last product, the time tag is that of the last product plus one
microsecond.

| Limit | Value |
| --- | --- |
| Products in a burst | 1 to 64 |
| Fill bytes in a product | 1 to 65536 |
| Ticks in a row without a product, after which the burst is given up | 100 |

## Commands, events and telemetry

| Kind | Name | Meaning |
| --- | --- | --- |
| Command | `BURST(count, size, priority)` | Start a burst; `BUSY` during a burst, `VALIDATION_ERROR` outside the limits |
| Command | `STOP` | End the burst in progress |
| Event | `BurstStarted(burst, count, size, priority)` | A burst was accepted |
| Event | `BurstComplete(burst, count, ticks, bufferWaits)` | Every product was handed to the writer |
| Event | `BurstAborted(burst, written, count)` | Given up for want of buffers (warning high) |
| Event | `BurstStopped(burst, written, count)` | Ended by `STOP` |
| Event | `BurstRefused(reason)` | `COUNT`, `SIZE` or `BUSY` (warning low) |
| Telemetry | `Bursts` | Bursts started since start-up |
| Telemetry | `ProductsWritten` | Products handed to the writer since start-up |
| Telemetry | `Remaining` | Products of the burst in progress still to write |
| Telemetry | `BufferWaits` | Ticks, since start-up, that ended for want of a buffer |

"Written" means handed to `DpManager`; `DpWriter` reports the file (`FileWritten`) and its failures.

## Unit tests

| Test | Covers |
| --- | --- |
| `burst` | DPB-001, DPB-005: products, records, priority, exact size, numbering across bursts |
| `smallest_and_largest` | DPB-001: 1 x 1 byte, 64 x 65536 bytes, sizes at a record boundary |
| `refused` | DPB-002: count and size at 0, one above the maximum and at the top of the type |
| `busy` | DPB-002: a burst during a burst |
| `waits_for_buffers` | DPB-003 |
| `gives_up_without_buffers`, `waits_in_a_row_only` | DPB-004 |
| `stop` | DPB-007 |
| `idle` | No burst: the tick does nothing |
| `time_tags_differ` | DPB-006 |
