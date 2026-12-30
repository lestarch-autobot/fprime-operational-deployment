# Soak run

A long run of the deployment on hardware, mostly as operations would run it and lightly stressed, set up and
judged by CI with no person in the loop. It answers three questions: does the software keep working for
weeks, does anything new go wrong, and does anything grow (memory, files, disk).

The general parts are tools of other repositories, usable by another deployment:

| Part | Where |
| --- | --- |
| Conductor, pass record, report per window, known-issue filter, growth trends, stress planner | [`fprime-link-emulator`](https://github.com/lestarch-autobot/fprime-link-emulator) (`fprime_link_emulator.conduct`) |
| Services on the bench, the artifact, the repeating judgement | `soak-setup`, `soak-test`, `soak-summary` of [`fprime-actions`](https://github.com/lestarch-autobot/fprime-actions) |
| Pass tests, sequences, scheduler rows, rules of the plan, known-issue list, samples | This deployment (`soak/`, [`test/ops`](../test/ops/README.md), `seq/`) |

## What runs

```
runner (ground host)                                     flight computer
  service fprime-soak-gds-operational                      service fprime-soak-fsw-operational
    soak/ground.sh: the conductor                            Operational_OperationalDeployment
      fprime-yamcs, link emulator  <------- TCP 50001 ----     PrmDb.dat, seqSched.tbl, startup.wasm
      stress planner (soak/stress.yml)
      one pytest per pass (test/ops)
      soak/sample.sh after each pass  ------- ssh ------->
```

The conductor writes one line per pass to `run/passes.jsonl` and one sample per pass to `run/samples.jsonl`.
CI only reads them: `Soak Test` sends nothing to the flight software.

| Workflow | When | What it does |
| --- | --- | --- |
| `Soak Setup` | A release, or by hand | Builds flight software, sequences and scheduler table on the runner, runs the ground unit tests, assembles the artifact (`soak/assemble.sh`), replaces both services. A new run starts with an empty record |
| `Soak Test` | Every 2 h | `fprime-operational-ground soak-report soak/stress-context.json --window --stale-hours 6` in the install directory |
| `Soak Summary` | By hand | The report of the whole run, never failing |

## The plan

[`stress.yml`](stress.yml) holds the rules; the plan is drawn from its seed in blocks of 4 h, so the same
rules give the same plan and a failure can be run again.

- **Planning pass**, first of each block (kind `morning`): the only pass in which the ground sends. It stages
  the sequences and writes the rows of the block to both scheduler tables.
- **Every other pass listens only.** What happens on board in a block (bursts of products, the tidy) runs from
  rows the planning pass wrote.
- **About 8 passes in 10 are not disturbed.** The rest carry one disturbance:

| Disturbance | What happens | How the pass is judged |
| --- | --- | --- |
| `radio-cut` | The emulator ends the radio part-way through the pass | As any open-loop pass; the cut file is reported by the catalog (deployment issue 15, known) |
| `loss` | Downlink frame loss 10% for the pass (`fprime-link-emulator-ctl`), set back after it | Files that arrive are whole |
| `kill` | `soak/kill.sh`: SIGKILL to the flight software half-way through a pass, once every second block; the service starts it again | The start count rises by exactly one; the next pass, planning or not, allows that one restart and no other |
| Silent block | Once a day a block has only its planning pass: 4 h without contact | The contact after it |

Left out on purpose, because each stops the run by a cause already reported: two catalog builds at once
(nasa/fprime 6725), a kill during `PRM_SAVE_FILE` (6686), a damaged `DpState.dat` (6724), a full disk, a
command flood.

## Cleanup

What is known to fill up, and what the plan does about it:

| Fills up | Cleanup |
| --- | --- |
| State file of sent products (4096 slots) | `ops_tidy.wasm` as a row of the collection table, `tidy_delay_s` (120 s) after each planning pass, link closed, left out when the next pass is too near. The soak plans no collection (`collect_at` is empty): a timelapse would hold the collection sequencer for hours and the tidy rows would wait behind it |
| Products waiting on board | A sent product is deleted on board by CFDP. The first data pass of every 6th block is a 25 min drain pass. `dp_files` is sampled and its trend says when 4096 would be reached |
| `uplink/`, `/tmp` on the flight computer | A failed uplink leaves nothing (`rx_keep_incomplete` = `DELETE`); staged sequences have fixed names and are written over. Both are sampled |
| Record on the ground | The ground logs of a pass that passed (`run/results/<pass>-gds`, about 10 MB a pass) are deleted after `keep_results_h` (48 h); its log, JUnit report and observations stay, and so does everything of a pass that did not pass, whose disturbance command failed, or that has no record (the conductor was down). A pass let through as a known issue counts as not passed, so its logs stay. `ground_run_kb` is sampled |
| YAMCS archive (`yamcs-data`) | Rows older than `keep_archive_h` (24 h) are deleted, but around a pass kept as above, and never within 2 min before a pass or in one. The YAMCS parameter archive, `cfdp` and `alarms` are not deleted from. Most of the size is write-ahead log that YAMCS folds away only when it starts (382 MB became 8 MB of data in a trial), so the conductor starts `fprime-yamcs` again when `yamcs-data` is over `archive_restart_mb` (400 MB): between passes, at most once in 24 h. `ground_archive_kb` is sampled |

## How a run is judged

`Soak Test` judges the **window** since the judgement before it (`run/judged.json`), so a failure fails one
job and the next only if it happens again. It fails on:

- a pass of the window that failed or was missed for a cause not on the known-issue list;
- a restart of the flight software that no `kill` accounts for;
- a FATAL or an unlisted WARNING_HI event, in realtime or in the record;
- a conductor that recorded nothing for 6 h without being stopped on purpose;
- a trend whose rule says `fail: true` (none does yet).

The report also lists, over the whole run: each known-issue entry with how often it was met, each
disturbance with how often it ran, and each sampled value with its growth per day.

### Known issues

[`../test/ops/known-warnings.yml`](../test/ops/known-warnings.yml) is the one list. An entry is
`{event, issue, why}` for a WARNING_HI event, or `{failure, issue, why}` for a text found in the message of a
failed test; `issue` is the URL of the report and is required. A listed outcome is shown in the report and
does not fail it.

**The entry is removed in the change that brings the fix.** `Soak Setup` runs on every release, so the run
that carries the fix also runs without the filter, and the issue cannot stay hidden. An entry that the report
shows as never met is a candidate for removal.

### Growth

[`sample.sh`](sample.sh) prints one JSON object after each pass: memory, threads and open files of the flight
software, files and size of `DpCat`, files in `uplink/` and `/tmp`, disk use on both hosts, size of the
record and of the YAMCS archive. [`trends.yml`](trends.yml) says what is asked of each: a least-squares line
over the run (from the last start, for values that reset with one), stated as growth per day and, with a
`limit`, the date the limit would be reached. No trend fails the report yet; set `fail: true` on a rule once
the first weeks show what is normal.

## Setting a bench up

Once per bench, by a person:

1. **Runner.** A self-hosted runner of this repository on the ground host with the label `soak-test`, of the
   architecture and C library of the flight computer (the build is native). On it: Python 3 with `venv`,
   CMake and a C++ compiler, Rust with the target `wasm32v1-none` and `fprime-wasm` (`seq/README.md`) in
   `~/.cargo/bin`.
2. **SSH.** The runner user reaches the flight computer by key without a prompt (`fprime@192.168.10.2` here;
   `fsw-ip` in `soak-setup.yml`, `SOAK_FSW_HOST` for `sample.sh` and `kill.sh`).
3. **Services without `sudo`.** `loginctl enable-linger` for the runner user and for the user on the flight
   computer, so that their user services run with nobody logged in. The workflows use `service-scope: user`.
4. **Network.** The flight computer reaches port 50001 of the ground host (`fsw-args`).

Then run `Soak Setup`. To stop the run: `systemctl --user stop fprime-soak-gds-operational` on the ground
host and `fprime-soak-fsw-operational` on the flight computer.

To look at a run on the ground host, in `~/fprime-soak-operational`:

```shell
PATH=venv/bin:$PATH fprime-operational-ground soak-report soak/stress-context.json   # whole run, no window
journalctl --user -u fprime-soak-gds-operational -f                                   # the conductor
ls run/results                                                                        # per pass: log, JUnit, observations
```

## Using this for another deployment

1. Write the pass tests and a context for them; the conductor needs only a command per pass
   (`fprime-link-emulator-conduct`, or a few lines as [`conduct.py`](../../../ground/src/fprime_operational_ground/conduct.py)).
2. Write the rules of the plan, the known-issue list, the sample command and the trend rules.
3. Assemble the artifact of `soak-setup` (flight binary, `ground/`, `flight/`, `requirements.txt`) and call
   the three actions with `ground-command`, `judge-command` and `summary-command`.
