"""Standard ground run: fprime-yamcs (with its fprime-comm-bridge) behind fprime-link-emulator.

    flight software --tcp--> link emulator --tcp--> fprime-comm-bridge --udp--> YAMCS

fprime-yamcs 0.2.4 does not start fprime-gds start-up plugins, so the link emulator is started here rather than by
its GDS plugin.
"""

from __future__ import annotations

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


def run(
    dictionary: Path,
    config: Path | None,
    flight: str,
    bridge_port: int,
    control: str,
    logs: Path,
    yamcs_arguments: list[str],
) -> int:
    """Start both processes, wait for either to exit or for a signal, then stop both."""
    logs.mkdir(parents=True, exist_ok=True)
    if "--yamcs-config-dir" not in yamcs_arguments:
        directory = yamcs_config.write(logs / "yamcs-config")
        yamcs_arguments = ["--yamcs-config-dir", str(directory), *yamcs_arguments]
    commands = {
        "fprime-yamcs": yamcs_command(dictionary, bridge_port, logs, yamcs_arguments),
        "fprime-link-emulator": emulator_command(
            dictionary, config, flight, bridge_port, control, logs
        ),
    }
    processes = {}
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        for name, command in commands.items():
            log = open(logs / f"{name}.log", "wb")  # noqa: SIM115 (the child process keeps it)
            processes[name] = subprocess.Popen(
                command, stdout=log, stderr=subprocess.STDOUT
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
                process.kill()
