"""Commanding in a test over a link that loses data: every step is resent until answered, then asserted.

Wraps the F Prime integration test API (commands, events, telemetry through YAMCS) and the YAMCS session of
this package (CFDP and the downlink bucket).
"""

from __future__ import annotations

import time

from fprime_gds.common.testing_fw import predicates

from . import retry

DISPATCHER = "CdhCore.cmdDisp"
# States of the sequencer in which it accepts RUN: IDLE before its first sequence, READY after any
IDLE_STATES = ("IDLE", "READY")


class CommandFailed(AssertionError):
    """The flight software answered that the command failed: resending is not the remedy."""


class NoEnd(AssertionError):
    """No end of a sequence was reported: it may have ended with the report lost, or still be running."""


class Flight:
    def __init__(self, api, session, wait_s: float):
        self.api = api
        self.session = session
        self.wait_s = wait_s

    def mark(self) -> int:
        """Position in the event history: events after it are new."""
        return self.api.get_event_test_history().size()

    def seen(self, event: str, start: int, timeout: float = 0.0):
        return self.api.await_event(event, start=start, timeout=timeout)

    def command(self, name: str, args=(), done=None, tries: int = retry.TRIES) -> int:
        """Send a command until its completion arrives; return the number of sends.

        `done` guards a command that must not run twice (retry.attempt). A completion of an earlier copy
        answers a later one: the count starts at the first send. After a resend the other copies may still be
        answered; they are waited for, so that a late completion is not taken for the answer to the next
        command of the same opcode.
        """
        opcode = self.api.translate_command_name(name)
        completed = self.api.get_event_pred(f"{DISPATCHER}.OpCodeCompleted", [opcode])
        failed = self.api.get_event_pred(f"{DISPATCHER}.OpCodeError", [opcode, None])
        either = predicates.satisfies_any([completed, failed])
        first = self.mark()

        def answered(wait_s: float) -> bool:
            found = self.api.find_history_item(
                either, self.api.get_event_test_history(), start=first, timeout=wait_s
            )
            if found is not None and failed(found):
                raise CommandFailed(f"{name} {list(args)}: {found.get_display_text()}")
            return found is not None

        sends = retry.attempt(
            f"{name} {list(args)}",
            lambda: self.api.send_command(name, list(args)),
            answered,
            self.wait_s,
            done,
            tries,
            self.api.log,
        )
        if sends > 1:
            retry.until(lambda: len(self._matching(either, first)) >= sends, self.wait_s, 0.5)
        return sends

    def _matching(self, predicate, start: int) -> list:
        return [item for item in self.api.get_event_test_history().retrieve(start) if predicate(item)]

    def busy(self, sequencer: str):
        """True when realtime telemetry shows the sequencer running, False when idle, None without a sample."""
        state = self.fresh(f"Operational.{sequencer}.ControllerState", self.wait_s)
        return None if state is None else str(state) not in IDLE_STATES

    def run_sequence(self, sequencer: str, file: str, timeout_s: float) -> None:
        """Run a sequence on one sequencer and wait for it to succeed.

        The sequencer is commanded directly: it refuses a second RUN while busy, so a resend whose first copy
        arrived cannot start the sequence twice. Before every resend the start event and the state of the
        sequencer in realtime telemetry are checked: either shows that the first copy arrived. A sequence
        that started and ended with both its answer and its start event lost is not seen by this check, so
        only a sequence that is safe to run again is run from the ground (NoEnd).
        """
        first = self.mark()
        started = f"Operational.{sequencer}.SequenceStarting"

        def running() -> bool:
            return self.seen(started, first) is not None or bool(self.busy(sequencer))

        try:
            self.command(f"Operational.{sequencer}.RUN", [file, "NO_BLOCK"], done=running)
        except CommandFailed:
            if self.seen(started, first) is None:  # refused, and not because an earlier copy is running
                raise
        succeeded = self.api.get_event_pred(f"Operational.{sequencer}.SequenceSucceeded")
        ended = predicates.satisfies_any(
            [succeeded]
            + [
                self.api.get_event_pred(f"Operational.{sequencer}.{name}")
                for name in ("SequencePanic", "SequenceTrapped", "SequenceExited", "SequenceHostFailure",
                             "SequenceCancelled", "FileOpenError", "ModuleLoadFailed")
            ]
        )
        found = self.api.find_history_item(ended, self.api.get_event_test_history(), start=first, timeout=timeout_s)
        if found is None:
            raise NoEnd(f"{file} on {sequencer}: no end of the sequence in {timeout_s:.0f} s")
        assert succeeded(found), f"{file} on {sequencer}: {found.get_display_text()}"

    def fresh(self, channel: str, timeout_s: float):
        """A sample of the channel that arrives from now on, or None."""
        found = self.api.await_telemetry(channel, timeout=timeout_s)
        return None if found is None else found.get_val()

    def uplink(self, data: bytes, destination: str, tries: int = retry.TRIES) -> int:
        """Uplink a file by CFDP class 2 until the ground reports it complete; return the number of transfers.

        Sending the same file again is harmless. A transfer that did not complete in its time is cancelled
        before the next, so that two do not share the uplink.
        """
        state = [None]

        def send() -> None:
            if state[0] is not None:  # the cancel of the try before, or what made it fail at once, settles
                time.sleep(self.wait_s)
            state[0] = self.session.uplink(data, destination, reliable=True, cancel_unfinished=True)

        return retry.attempt(
            f"uplink of {destination}", send, lambda _: state[0] == "COMPLETED", 0.0, None, tries, self.api.log
        )

    def realtime_events(self, start: int = 0) -> list:
        """(name, severity, seconds) of every event received since the position."""
        items = self.api.get_event_test_history().retrieve(start)
        return [
            (item.get_template().get_full_name(), item.get_severity().name, item.get_time().get_float())
            for item in items
        ]
