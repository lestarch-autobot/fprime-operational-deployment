# fprime-operational-ground

Ground tooling of the operational deployment, as one command: `fprime-operational-ground`.

```shell
pip install -r requirements.txt     # fprime-yamcs, fprime-gds, fprime-link-emulator
pip install ./ground
```

## Starting the ground

```shell
fprime-operational-ground up --dictionary <OperationalDeploymentTopologyDictionary.json> \
    --link-config Operational/OperationalDeployment/link/link-emulator.yml \
    --flight listen:<address the Pi reaches>:50001 -- --yamcs-data-dir runs/<run>/yamcs-data
```

```text
deployment --tcp--> fprime-link-emulator (--flight) --tcp--> fprime-comm-bridge (--bridge-port) --udp--> YAMCS
```

`up` runs `fprime-yamcs`, which starts YAMCS and `fprime-comm-bridge`, and `fprime-link-emulator` in front
of the bridge, until it is interrupted or one of them exits. Their output goes to `--logs`. Arguments after
`--` are passed to `fprime-yamcs`. The link emulator is started here because `fprime-yamcs` does not load the
start-up plugins of `fprime-gds`; with the F´ GDS, the plugin of the emulator does it (project README).

`up` writes the YAMCS configuration to `<logs>/yamcs-config`: the configuration of the installed `fprime-yamcs`
plus a CFDP entity (ground entity 100, deployment entity 42, bucket `cfdpDown`) on the file APID. Without it
YAMCS has no CFDP service and `uplink` and the data product downlink do not work. Pass `--yamcs-config-dir`
after `--` to use another configuration.

Use one `--yamcs-data-dir` per run: a run is one deployment, and its archive should hold that run only.

## Operating

Every command below takes `--yamcs <host:port>` (default `localhost:8090`) before the command name.

| Command | Does |
| --- | --- |
| `cmd <component.COMMAND> [name=value ...]` | Sends a command, then prints the latest events |
| `events [count]` | Prints the latest events |
| `tlm <substring> ...` | Prints the current value of the matching channels |
| `uplink <file> <destination> [--reliable]` | Uplinks a file by CFDP, class 1 or class 2 |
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
