# Operations tests: the conducted run

A run is conducted by three things, each started by one command:

1. **Ground**: `fprime-yamcs -c fprime-gds.yml`. The file names the dictionary, the framing, the YAMCS
   configuration and the link emulator, which fprime-yamcs starts as its plugin. Nothing else is passed.
2. **Tests**: `test_morning.py` and `test_pass.py`, F Prime integration tests through the YAMCS transport
   (`--data-transport-selection yamcs`). They do the work of a pass.
3. **Conductor**: `fprime-operational-ground conduct context.json --config fprime-gds.yml`. It starts the
   ground, keeps the pass plan `days` days ahead, runs the test of each pass shortly before its time, and
   writes the record. It sends nothing to the flight software itself. It runs until SIGINT or SIGTERM.

```
fprime-operational-ground conduct soak/context.json --config fprime-gds.yml   # until stopped
fprime-operational-ground soak-report soak/context.json --stale-hours 16      # what the soak job publishes
```

## The morning test

Runs `morning_lead_s` before the morning pass. In order, stopping at the first step that fails:

| Step | What it does |
| --- | --- |
| Plan | Generates the passes of today and the next `days - 1` days with `fprime-link-emulator`'s generator and loads the plan into the emulator. A day planned before is planned the same again (same seed) |
| Build | Writes one morning sequence per scheduler table from the copy of the tables on the ground: `morning_pass.wasm` (pass rows: start, end, bursts) and `morning_collect.wasm` (collection rows). Rows already on board are not written again; rows no longer planned are disabled. Each ends with `SAVE_TABLE` |
| Open | Waits for the pass row to open the link. If no telemetry arrives (first day, lost table), opens it from the ground |
| Start count | Reads `BootCount` and records a restart since the last pass |
| Stage | Uplinks the sequences the rows run (`pass_open`, `pass_start`, `pass_end`, `burst`, `timelapse`) by CFDP class 2, when new or changed. `pass_start.wasm` opens the link and starts the catalog; `pass_end.wasm` closes it |
| Patch | Uplinks each morning sequence by CFDP class 2 and runs it by command on `wasmSeq1`; requires `SequenceSucceeded` and `TableSaved`. Only then is the copy of the tables on the ground updated |
| Scan | Realtime events of the pass: no FATAL, no WARNING_HI outside the allowed list |

## The pass test

Runs `pass_lead_s` before a short or evening pass. It only listens: the flight software opens the link, sends
its catalog by CFDP class 2 and closes the link, all from its scheduler rows.

| Check | Fails when |
| --- | --- |
| The link opened | No realtime telemetry within 60 s of the scheduled opening |
| No restart | `BootCount` differs from the pass before |
| Files arrived correct | No data product came down, or a file that came down fails its header or data hash |
| Realtime events | A FATAL, or a WARNING_HI outside the allowed list |
| Recorded events | The same, in the event containers that came down: they cover the time the link was closed |

Class 2 is chosen so that files arrive despite loss; the test does not look for retransmissions.

## Resending

Every step that sends is resent when no answer arrives within the round trip: light time both ways (from the
emulator profile, `link_config`), 2 s for the flight software and 2 s of margin (6.4 s on `moon.yml`). After 5
tries the step fails with an assertion and the test stops.

A resend cannot tell a lost command from a lost answer. What may run twice is resent as is (`SET_LINK`,
`SetChannelFlow`, a file uplink). What must not is checked first:

| Step | Before a resend | Why a second copy is harmless anyway |
| --- | --- | --- |
| Run a morning sequence | `SequenceStarting` of the sequencer since the first send: if seen, nothing is resent | The sequencer is commanded directly and refuses `RUN` while busy; the sequence itself only sets rows to fixed indexes |

## Allowed warnings

[`known-warnings.yml`](known-warnings.yml) lists the WARNING_HI events that do not fail a pass. Each entry
names the issue that reports the behaviour; an entry without one is refused. FATAL cannot be allowed.

## The record

In `run_dir` of the context: `passes.jsonl` (one line per pass: verdict `pass`, `fail` or `missed`, and what
the test observed), `results/` (per pass: observations, JUnit report, test log), `products/` (the files that
came down), `summary.json` and `summary.md` (the soak report). A pass that ended while the conductor was not
running is recorded as `missed`.

## Context file

JSON; paths are relative to the file. `run_dir`, `plan`, `tables`, `dictionary`, `seq_dir` and
`known_warnings` are required. See `Context` in `ground/src/fprime_operational_ground/ops.py` for the rest
and their defaults (`days`, `seed`, `timezone`, `collect_at`, `bursts`, leads). `generate: false` keeps a
plan written by hand, for a compressed day; add `--once` to end with the plan.
