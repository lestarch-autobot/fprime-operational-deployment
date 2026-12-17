# fprime-operational-ground

Ground tooling of the operational deployment, as one command: `fprime-operational-ground`.

```shell
pip install -r requirements.txt     # fprime-gds, fprime-link-emulator
pip install ./ground
```

## Starting the ground

`fprime-yamcs` in `Operational/OperationalDeployment` starts the run on hardware without this package.
`up` starts the same run from any directory, and stops every process it started on SIGINT or SIGTERM.

```shell
fprime-operational-ground up --dictionary <OperationalDeploymentTopologyDictionary.json> \
    --link-config Operational/OperationalDeployment/link/moon.yml \
    --flight listen:<address the Pi reaches>:50001 -- --yamcs-data-dir runs/<run>/yamcs-data \
    --yamcs-config-dir Operational/OperationalDeployment/yamcs
```

The link profile and the YAMCS configuration go together: `moon.yml` with the configuration fprime-yamcs
ships fails a 60 kB uplink. `link/link-emulator.yml` without `--yamcs-config-dir` is the lossless link of
the native run.

```text
deployment --tcp--> fprime-link-emulator (--flight) --tcp--> fprime-comm-bridge (--bridge-port) --udp--> YAMCS
```

`up` runs `fprime-yamcs`, which starts YAMCS and `fprime-comm-bridge`, with `fprime-link-emulator` in front
of the bridge, until it is interrupted or a process it started exits. Output goes to `--logs`. Arguments
after `--` are passed to `fprime-yamcs`. What `up` does depends on the installed `fprime-yamcs`:

| `fprime-yamcs` | Link emulator | CFDP entity of YAMCS |
| --- | --- | --- |
| 0.3.0a2 or later (installed by `requirements.txt`) | Started by `fprime-yamcs` through the emulator's GDS plugin | In its own configuration |
| 0.2.4 | Started by `up` | Added by `up`, which writes the configuration to `<logs>/yamcs-config` |

The CFDP entity is ground entity 100, deployment entity 42, bucket `cfdpDown`. With 0.2.4, pass
`--yamcs-config-dir` after `--` to use another configuration; it then needs its own CFDP service.

Use one `--yamcs-data-dir` per run: a run is one deployment, and its archive should hold that run only.

## Operating

Every command below takes `--yamcs <host:port>` (default `localhost:8090`) before the command name.

| Command | Does |
| --- | --- |
| `cmd <component.COMMAND> [name=value ...]` | Sends a command, then prints the latest events |
| `events [count]` | Prints the latest events |
| `tlm <substring> ...` | Prints the current value of the matching channels |
| `uplink <file> <destination> [--reliable] [--timeout <s>]` | Uplinks a file by CFDP, class 1 or class 2. Waits for the transfer to end: by default 120 s and 1 s for each 200 bytes, which covers the 4 kbit/s uplink of `moon.yml` |
| `plan-morning --plan <pass plan> --day <YYYY-MM-DD> -o <morning.rs> [--days 3] [--collect-at HH:MM ...] [--bursts] [--state ops-tables.json]` | Writes the source of the morning sequence from the pass plan of `fprime-link-emulator-plan` and the ground copy of both scheduler tables, and records the rows in that copy. See "Passes and collection runs" in the project README |
| `dp-list [substring]` | Lists the files the deployment has downlinked |
| `dp-fetch [names ...] [--output dir] [--dictionary d] [--jpeg]` | Downloads data products, checks their hashes, and decodes them |
| `dp-check <file.fdp> ... [--dictionary d] [--jpeg]` | The same checks on local files |

```shell
fprime-operational-ground cmd RpiCamera.rpiCameraManager.TAKE_IMAGE
fprime-operational-ground cmd DataProducts.dpCat.BUILD_CATALOG
fprime-operational-ground cmd DataProducts.dpCat.START_XMIT_CATALOG wait=NO_WAIT remainActive=false
fprime-operational-ground dp-fetch --output products --jpeg     # products/<name>.jpg
```

- `fprime-operational-ground <command> --help` lists every option of a command.
- `--dictionary` decodes a product to JSON with `fprime-dp`, which also decompresses it. `--jpeg` takes
  precedence over it.
- `--jpeg` writes the picture of a camera product; any other product fails the command.
- The destination of `uplink` is relative to the receive directory of the deployment (`uplink/`). Class 1 is
  unacknowledged: `COMPLETED` means the ground sent the file, and a destination the deployment refused shows
  only as the event `RxDestPathRejected`.
- A downlinked product stays on board until `DataProducts.dpCat.DELETE_DP` removes it.

## Tests

```shell
pip install './ground[dev]' && pytest ground
```
