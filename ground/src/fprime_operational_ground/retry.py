"""Resend over a link that loses data: wait the round trip, try again, and stop at a limit.

A command is lost now and then on the link of moon.yml (0.5% of frames, in bursts), and so is its answer. A resend cannot tell
the two apart, so a command that must not run twice is given `done`: a check of telemetry or events that says
the first copy arrived, made before every resend.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

import yaml

TRIES = 5
# Seconds between the arrival of a command and its answer leaving: command dispatch and the 1 Hz downlink cycle
SOFTWARE_DELAY_S = 2.0
MARGIN_S = 2.0


class RetriesExhausted(AssertionError):
    """No answer after every try: the test must not go on as if the step had happened."""


def round_trip_s(link_config: Path | None) -> float:
    """Seconds to wait for an answer: light time both ways (emulator profile), software delay and margin.
    Without a profile the link has no light time: software delay and margin only."""
    light = 0.0
    if link_config is not None:
        profile = yaml.safe_load(Path(link_config).read_text(encoding="utf-8")) or {}
        for direction in ("uplink", "downlink"):
            shaping = profile.get(direction) or {}
            light += float(shaping.get("latency_s", 0.0)) + float(shaping.get("jitter_s", 0.0))
    return light + SOFTWARE_DELAY_S + MARGIN_S


def attempt(
    what: str,
    send: Callable[[], None],
    answered: Callable[[float], bool],
    wait_s: float,
    done: Callable[[], bool] | None = None,
    tries: int = TRIES,
    log: Callable[[str], None] = print,
) -> int:
    """Send until answered, at most `tries` times; return the number of sends.

    answered(wait_s) waits up to wait_s seconds for the answer. done() is asked before each resend: true means
    the earlier copy took effect and nothing is sent again.
    """
    if tries < 1:
        raise ValueError("tries must be at least 1")
    for count in range(1, tries + 1):
        send()
        if answered(wait_s):
            return count
        log(f"{what}: no answer to try {count} of {tries} in {wait_s:.1f} s")
        if done is not None and done():
            log(f"{what}: took effect, the answer was lost")
            return count
    raise RetriesExhausted(f"{what}: no answer after {tries} tries of {wait_s:.1f} s")


def until(check: Callable[[], bool], timeout_s: float, period_s: float = 1.0) -> bool:
    """Poll check until it is true or timeout_s has passed."""
    deadline = time.monotonic() + timeout_s
    while True:
        if check():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(period_s)
