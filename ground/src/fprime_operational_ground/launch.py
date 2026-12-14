"""Standard ground run: fprime-yamcs (with its fprime-comm-bridge) behind fprime-link-emulator.

    flight software --tcp--> link emulator --tcp--> fprime-comm-bridge --udp--> YAMCS

An fprime-yamcs with the CFDP entity (after 0.2.4) also starts fprime-gds start-up plugins: it is given the
options of the link emulator plugin and starts the emulator itself. fprime-yamcs 0.2.4 does neither, so the
CFDP entity is added to its configuration and the link emulator is started here.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import yamcs_config

LOOPBACK = "127.0.0.1"


def yamcs_command(
    dictionary: Path, bridge_port: int, logs: Path, extra: list[str]
) -> list[str]:
    return [
        "fprime-yamcs",
        "-n",
        "--dictionary",
        str(dictionary),
        "--communication-selection",
        "tcp-fast-server",
        "--tcp-fast-address",
        LOOPBACK,
        "--tcp-fast-port",
        str(bridge_port),
        "--skip-browser-open",
        "--logs",
        str(logs),
        *extra,
    ]


def emulator_command(
    dictionary: Path,
    config: Path | None,
    flight: str,
    bridge_port: int,
    control: str,
    logs: Path,
) -> list[str]:
    command = [sys.executable, "-m", "fprime_link_emulator"]
    if config is not None:
        command += ["--config", str(config)]
    return command + [
        "--flight",
        flight,
        "--ground",
        f"connect:{LOOPBACK}:{bridge_port}",
        "--control",
        control,
        "--dictionary",
        str(dictionary),
        "--log-file",
        str(logs / "link-emulator-events.jsonl"),
    ]


def plugin_arguments(config: Path | None, flight: str, control: str) -> list[str]:
    """Options of the link emulator plugin; its ground endpoint defaults to the fprime-comm-bridge."""
    arguments = ["--link-emulator-flight", flight, "--link-emulator-control", control]
    if config is not None:
        arguments += ["--link-emulator-config", str(config)]
    return arguments


def commands(
    dictionary: Path,
    config: Path | None,
    flight: str,
    bridge_port: int,
    control: str,
    logs: Path,
    yamcs_arguments: list[str],
    plugins: bool,
) -> dict[str, list[str]]:
    """Processes of the run: fprime-yamcs alone when it starts the emulator plugin, else both."""
    if plugins:
        extra = [*plugin_arguments(config, flight, control), *yamcs_arguments]
        return {"fprime-yamcs": yamcs_command(dictionary, bridge_port, logs, extra)}
    return {
        "fprime-yamcs": yamcs_command(dictionary, bridge_port, logs, yamcs_arguments),
        "fprime-link-emulator": emulator_command(
            dictionary, config, flight, bridge_port, control, logs
        ),
    }


def _accept_interrupt() -> None:
    """A run started in the background ignores SIGINT, and its children would inherit that."""
    signal.signal(signal.SIGINT, signal.SIG_DFL)


def run(
    dictionary: Path,
    config: Path | None,
    flight: str,
    bridge_port: int,
    control: str,
    logs: Path,
    yamcs_arguments: list[str],
) -> int:
    """Start the processes, wait for one to exit or for a signal, then stop them."""
    logs.mkdir(parents=True, exist_ok=True)
    plugins = yamcs_config.has_cfdp()
    if not plugins and "--yamcs-config-dir" not in yamcs_arguments:
        directory = yamcs_config.write(logs / "yamcs-config")
        yamcs_arguments = ["--yamcs-config-dir", str(directory), *yamcs_arguments]
    started = commands(
        dictionary, config, flight, bridge_port, control, logs, yamcs_arguments, plugins
    )
    processes = {}
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    # a run started in the background inherits an ignored SIGINT
    signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        for name, command in started.items():
            log = open(logs / f"{name}.log", "wb")  # noqa: SIM115 (the child process keeps it)
            processes[name] = subprocess.Popen(
                command,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                preexec_fn=_accept_interrupt,
            )
            print(f"[INFO] {name} started, log {log.name}")
        while all(process.poll() is None for process in processes.values()):
            time.sleep(1)
        for name, process in processes.items():
            if process.poll() is not None:
                print(
                    f"[ERROR] {name} exited with {process.returncode}", file=sys.stderr
                )
        return 1
    except KeyboardInterrupt:
        print("[INFO] Stopping")
        return 0
    finally:
        for process in processes.values():
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
        for process in processes.values():
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                # the group, so that the processes it started do not outlive it
                os.killpg(process.pid, signal.SIGKILL)
