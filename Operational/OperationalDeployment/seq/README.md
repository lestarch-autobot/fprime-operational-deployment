# operational_sequences

F Prime sequences for this deployment, compiled to WebAssembly and run on board by
[`Svc::WasmSequencer`](https://github.com/nasa/fprime).

The deployment has four sequencers. `Operational.seqDispatcher.RUN` gives a sequence to the first free one of
`wasmSeq1` and `wasmSeq2`. `Operational.schedulerSeq` and `Operational.collectSeq` are outside that pool: the
first is run by `Operational.seqScheduler` (start-up and passes), the second by `Operational.collectScheduler`
(collection runs), each from its table.

| Sequence | Run by | Does |
| --- | --- | --- |
| `startup` | `seqScheduler`, 5 s after start | Builds the data product catalog |
| `pass_open` | `seqScheduler`, start of the morning pass | Opens the downlink |
| `pass_start` | `seqScheduler`, start of a short or evening pass | Opens the downlink, starts the catalog downlink |
| `pass_end` | `seqScheduler`, 15 s before the end of a pass | Closes the downlink, stops the catalog, freezes both CFDP channels, flushes the downlink queues |
| `burst` | `seqScheduler`, in the evening pass and between passes (`plan-morning --bursts`) | Starts a burst of 10 data products of 4096 bytes on `dpBurst` |
| `timelapse` | `collectScheduler` | A picture every 10 minutes for 8 hours |
| `morning` | the operator, after its uplink | Writes the rows of the next days and saves both tables. `src/bin/morning.rs` is written by `fprime-operational-ground plan-morning` and is not in the repository |
| `checkout`, `wait` | the integration tests | |

## Dependencies

1. Install Rust: https://doc.rust-lang.org/cargo/getting-started/installation.html

2. Install the Wasm target and `fprime-wasm` 0.2.0-rc.7, the version of the `fprime_*` crates in `Cargo.toml`. It
   links each sequence and writes its `.sym` file (`.cargo/config.toml`), so no other optimizer is needed:

```shell
rustup target add wasm32v1-none
cargo binstall fprime-wasm@0.2.0-rc.7
```

## Dictionary

The Rust API of the sequences is generated from `dictionary/OperationalDeploymentTopologyDictionary.json`, a
copy of the dictionary of the deployment. Copy the dictionary from
`build-artifacts/<platform>/Operational_OperationalDeployment/dict/` again after a change to the commands,
telemetry or parameters of the deployment.

## Building

```shell
fprime-wasm build
```

Builds `.wasm` binaries to `target/wasm32v1-none/release/*.wasm`.
These binaries can be uplinked and executed on-board by one of the sequencers.

> ![NOTE]
> `fprime-wasm build/test` are wrappers around the Cargo tool and will
> select the proper target/features needed.

## Adding a sequence

```shell
fprime-wasm add <name>
```

- `src/bin/<name>.rs`. The new sequence
- `tests/<name>.rs`. A template for testing this sequence

`fprime-wasm add` also hooks the sequence build into the Cargo (Rust) build system.

## Testing a sequence

```shell
fprime-wasm test
```

Builds the sequences, then runs every test in `tests/`.

## Verifying a sequence

```shell
fprime-wasm verify
```

Load each module into the on-board Wasm interpreter, without running it, and size what
that cost against the `sequencer.toml` limits. This is equivalent to the `LOAD` command
on-board to validate the sequence and make sure it _can_ load.

### Limits

`sequencer.toml` holds the default set of memory settings of the WasmSequencer. These
settings may be tuned to match your project's settings. Note that some of these settings
are mapped to per-sequencer-instance settings and therefore multiple `.toml` files may
be needed to model each instance.

Sequence limit files should be in the root directory.
The default `sequencer.toml` can be overriden per test with:

```rust
#[fprime_test(sequence = "checkout", limits = "sequencer-payload.toml")]
```

`fprime-wasm verify --limits <path>` sizes against one the same way.

## Dictionary

`dictionary/OperationalDeploymentTopologyDictionary.json` is this deployment's dictionary, and `build.rs` turns it into the
typed API the sequences call. Replace it from a newer release build and re-run
`fprime-wasm build`.
