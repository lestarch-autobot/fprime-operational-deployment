"""Commanding in a test over a link that loses data: every step is resent until answered, then asserted.

Wraps the F Prime integration test API (commands, events, telemetry through YAMCS) and the YAMCS session of
this package (CFDP and the downlink bucket).
"""

from __future__ import annotations

from fprime_gds.common.testing_fw import predicates

from . import retry

DISPATCHER = "CdhCore.cmdDisp"


class CommandFailed(AssertionError):
    """The flight software answered that the command failed: resending is not the remedy."""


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
        answers a later one: the count starts at the first send.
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

        return retry.attempt(
            f"{name} {list(args)}",
            lambda: self.api.send_command(name, list(args)),
            answered,
            self.wait_s,
            done,
            tries,
            self.api.log,
        )

    def run_sequence(self, sequencer: str, file: str, timeout_s: float) -> None:
        """Run a sequence on one sequencer and wait for it to succeed.

        The sequencer is commanded directly: it refuses a second RUN while busy, so a resend whose first copy
        arrived cannot start the sequence twice. The start event is checked before every resend.
        """
        first = self.mark()
        started = f"Operational.{sequencer}.SequenceStarting"
        try:
            self.command(
                f"Operational.{sequencer}.RUN", [file, "NO_BLOCK"], done=lambda: self.seen(started, first) is not None
            )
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
        assert found is not None, f"{file} on {sequencer}: no end of the sequence in {timeout_s:.0f} s"
        assert succeeded(found), f"{file} on {sequencer}: {found.get_display_text()}"

    def fresh(self, channel: str, timeout_s: float):
        """A sample of the channel that arrives from now on, or None."""
        found = self.api.await_telemetry(channel, timeout=timeout_s)
        return None if found is None else found.get_val()

    def uplink(self, data: bytes, destination: str, tries: int = retry.TRIES) -> int:
        """Uplink a file by CFDP class 2 until the ground reports it complete; return the number of transfers.

        Sending the same file again is harmless, so nothing is checked before a resend.
        """
        state = [None]

        def send() -> None:
            state[0] = self.session.uplink(data, destination, reliable=True)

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
