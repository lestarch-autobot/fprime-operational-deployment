# Operations tests: the conducted run

A run is conducted by three things, each started by one command:

1. **Ground**: `fprime-yamcs -c fprime-gds.yml`. The file names the dictionary, the framing, the YAMCS
   configuration and the link emulator, which fprime-yamcs starts as its plugin. Nothing else is passed.
2. **Tests**: `test_morning.py` and `test_pass.py`, F Prime integration tests through the YAMCS transport
   (`--data-transport-selection yamcs`). They do the work of a pass.
3. **Conductor**: `fprime-operational-ground conduct context.json --config fprime-gds.yml`. It starts the
   ground, keeps the pass plan `days` days ahead, runs the test of each pass shortly before its time, and
   writes the record. It sends nothing to the flight software itself. It runs until SIGINT or SIGTERM,
   which also ends a test in progress (recorded as `stopped`, and run again if the conductor is back while
   the pass lasts). Until a morning test has run in a run, no row on board opens a data pass: those passes
   are recorded as `waiting` and not judged. It refuses to start when a YAMCS already
   answers at its address: that one is not its own.

```
fprime-operational-ground conduct soak/context.json --config fprime-gds.yml   # until stopped
fprime-operational-ground soak-report soak/context.json --stale-hours 16      # what the soak job publishes
```

## The morning test

Runs `morning_lead_s` before the morning pass. In order, stopping at the first step that fails:

| Step | What it does |
| --- | --- |
| Plan | Generates the passes of today and the next `days - 1` days with `fprime-link-emulator`'s generator and loads the plan into the emulator. A day planned before is planned the same again (same seed); yesterday stays in the plan |
| Build | Writes one morning sequence per scheduler table from the copy of the tables on the ground: `morning_pass.wasm` (pass rows: start, end, bursts) and `morning_collect.wasm` (collection rows). Every row still to come is written again at the index it has; rows no longer planned are disabled. Each ends with `SAVE_TABLE` |
| Open | Waits for the pass row to open the link. If no telemetry arrives (first day, lost table), opens it from the ground |
| Start count | Reads `BootCount` and records a restart since the last pass; the test goes on, and its last step fails on it |
| Stage | Uplinks the sequences the rows run (`pass_open`, `pass_start`, `pass_end`, `burst`, `timelapse`) by CFDP class 2, when new or changed. `pass_start.wasm` opens the link and starts the catalog; `pass_end.wasm` closes it |
| Patch | Uplinks each morning sequence by CFDP class 2 and runs it by command on `wasmSeq1`; requires `SequenceSucceeded` and `TableSaved`. When either is not heard the sequence is run again, up to 5 times: it only sets rows and saves. Only then is the copy of the tables on the ground updated. The intended copy is kept as `<tables>.pending` meanwhile, and the next morning plans from it if this one did not finish, so the same rows are written over |
| Scan | Realtime events of the pass: no FATAL, no WARNING_HI outside the allowed list |
| No restart | Fails when `BootCount` changed since the last pass |

## The pass test

Runs `pass_lead_s` before a short or evening pass. It only listens: the flight software opens the link, sends
its catalog by CFDP class 2 and closes the link, all from its scheduler rows.

| Check | Fails when |
| --- | --- |
| The link opened | No realtime telemetry within 60 s of the scheduled opening |
| No restart | `BootCount` differs from the pass before |
| Files arrived correct | No data product came down, or a file that came down fails its header or data hash. Such a file fails the pass that first sees it, and is looked at again only when it has changed |
| Realtime events | A FATAL, or a WARNING_HI outside the allowed list |
| Recorded events | The same, in the event containers that came down: they cover the time the link was closed. Also when no event container came down: nothing was scanned |

Class 2 is chosen so that files arrive despite loss; the test does not look for retransmissions.

## Resending

Every step that sends is resent when no answer arrives within the round trip: light time both ways (from the
emulator profile, `link_config`), 2 s for the flight software and 2 s of margin (6.4 s on `moon.yml`). After 5
tries the step fails with an assertion and the test stops. After a resend, the answers to the other copies
are waited for, so that a late one is not taken for the answer to the next command.

A resend cannot tell a lost command from a lost answer. What may run twice is resent as is (`SET_LINK`,
`SetChannelFlow`, a file uplink). What must not is checked first:

| Step | Before a resend | Why a second copy is harmless anyway |
| --- | --- | --- |
| Run a morning sequence | `SequenceStarting` of the sequencer since the first send, and `ControllerState` in realtime telemetry: if the event is seen or the sequencer is not idle, nothing is resent | The sequencer is commanded directly and refuses `RUN` while busy; the sequence itself only sets rows to fixed indexes |
| Uplink a file | A transfer that did not complete in its time is cancelled before the next | The same file to the same name |

Only a sequence that is safe to run again is run from the ground: one that started and ended with its answer
and its start event both lost is not seen by the check.

## Allowed warnings

[`known-warnings.yml`](known-warnings.yml) lists the WARNING_HI events that do not fail a pass. Each entry
names the issue that reports the behaviour; an entry without one is refused, and so is a name that is not a
WARNING_HI event of the dictionary. FATAL cannot be allowed. An allowed event is allowed in any number, in
realtime and in the record.

## The record

In `run_dir` of the context: `passes.jsonl` (one line per pass: verdict `pass`, `fail`, `missed`, `stopped` or `waiting`, and what
the test observed), `results/` (per pass: observations, JUnit report, test log), `products/` (the files that
came down), `summary.json` and `summary.md` (the soak report). A pass that ended while the conductor was not
running is recorded as `missed`, from the first start of the conductor on (`conductor.json`).

The conductor, the record and the report are those of `fprime-link-emulator`
(`fprime_link_emulator.conduct`, its README section "Conducted runs"); this package says what a run of this
deployment is (`conduct.py`). With `--window` the report judges the records since the report before it, and
a failure whose message matches a `failure` entry of `known-warnings.yml` is listed and does not fail.

The report fails on a pass that failed or was missed, on a restart of the flight software that no disturbance accounts for, on a pass of the
plan that ended without a record, and, with `--stale-hours`, on a conductor that has put nothing on record
for that long. A conductor stopped on purpose (`soak/stop.sh`) is stated at the top of the
report and its silence is not a failure; one ended by a bare signal is silent, and fails. A pass whose test
was stopped and not run again before the pass ended is `missed`, a failure. A run in which no pass was judged
fails; `stopped` and `waiting` records are counted as not judged.

## Stress mode

`soak/stress-context.json` is the context of the soak: see [`soak/README.md`](../../soak/README.md). Its
entries beyond those above:

| Entry | Meaning |
| --- | --- |
| `stress` | Rules file of the stress planner; the conductor keeps the plan filled from it. Requires `generate: false` |
| `disturbances` | By name: `{command, after, at_fraction, restarts}`. The conductor runs `command` at that fraction of a pass whose plan entry names the disturbance, and `after` when the pass ended. `restarts` says one restart of the flight software is meant |
| `sample` | Command that prints one JSON object of numbers; run after each pass, kept in `samples.jsonl` |
| `trend_rules` | Rules of the trends the report fits to the samples |
| `tidy_delay_s` | `ops_tidy.wasm` is a row of the collection table this long after each morning pass |
| `test_timeout_s` | A pass test still running this long after its pass ended is killed, and the pass fails |
| `keep_results_h` | The ground logs of a pass that passed (`results/<pass>-gds`) are deleted after this many hours. Without it nothing is deleted |
| `keep_archive_h` | Rows of the YAMCS archive (see `archive_tables`) older than this many hours are deleted, but for the time from 15 min before to 15 min after a pass that did not pass, whose disturbance command failed, or that ended without a record. Without it nothing is deleted |
| `archive_tables` | What `keep_archive_h` deletes, any of `telemetry` (packets, table `tm`), `events`, `parameters` (`pp`) and `commands` (command history, `cmdhist`). All four without it |
| `archive_restart_mb` | The conductor starts `fprime-yamcs` again when `yamcs-data` is larger than this, between passes (none within 15 min) and at most once in 24 h: YAMCS folds its write-ahead logs away only when it starts. Without it the ground is never started again |

`{here}` in a command is the directory of the context file.

## Short-pass mode

A bench mode that turns the pass table over several times a day: a pass about every 10 minutes, 2.5 to
6 minutes long, about a third cut early by the radio. `soak/short_passes.py <pass-plan.json> <epoch>`
writes the plan in blocks of 4 h, each opened by a patch pass (kind `morning`) that writes the rows of
its block, and tells the emulator. It runs beside the conductor, whose context says `"generate": false`
(`soak/short-context.json`) so that the conductor does not write the daily plan over it. The planner
refuses a plan with more passes than free rows, hence the blocks.

## Wake mode

A device that is on only around its activities. With `power_on` and `power_off` in the context the conductor
runs the one command `wake_lead_s` (90) before each pass and activity and the other `wake_tail_s` (30) after
it; `soak/power.sh` starts and stops the flight software on the flight computer. Each switch is a line of
`power.jsonl` in the run directory.

| Entry | Meaning |
| --- | --- |
| `activities` | File of the activities that are not passes: a JSON list of `{name, start, end, sequence}`. Each is a row of the collection table; `sequence` defaults to `photos.wasm` (15 pictures, one a minute). No link is opened for it |
| `horizon_h` | A morning writes the rows of this many hours, not of `days` calendar days: for days shorter than a calendar day |
| `morning_downlink` | The morning pass sends the stored data too (`pass_start.wasm`) |
| `power_on`, `power_off` | The commands of the switch, as lists; both must be safe to repeat |

`fprime-operational-ground plan-wake` writes the pass plan and the activities of days of 6 h: a morning pass,
a photo activity outside the passes, a pass with a photo activity inside it, an evening pass 4 h after the
morning pass, then dark. `soak/wake-context.json` is the context of such a run.

What differs from a run that is always on:

- `SeqScheduler` skips, without an event, a row whose time passed while the flight software was off. The lead
  must cover the start of the flight software, and a row due outside every wake is not written.
- The start count rises at each wake. The tests require that it rose, and the report counts no restart.
- State the flight software does not keep across a start is lost at each sleep.

## Context file

JSON; paths are relative to the file. `run_dir`, `plan`, `tables`, `dictionary`, `seq_dir` and
`known_warnings` are required. See `Context` in `ground/src/fprime_operational_ground/ops.py` for the rest
and their defaults (`days`, `seed`, `timezone`, `collect_at`, `bursts`, leads). `generate: false` keeps a
plan written by hand, for a compressed day; add `--once` to end with the plan.
