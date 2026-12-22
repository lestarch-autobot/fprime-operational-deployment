import pytest

pytest.importorskip("fprime_gds")
from fprime_operational_ground.flight import Flight  # noqa: E402


class Sample:
    def __init__(self, value):
        self.value = value

    def get_val(self):
        return self.value


class Api:
    def __init__(self, state):
        self.state = state

    def await_telemetry(self, channel, timeout):
        assert channel == "Operational.wasmSeq1.ControllerState"
        return None if self.state is None else Sample(self.state)


@pytest.mark.parametrize(
    ("state", "busy"),
    [("IDLE", False), ("READY", False), ("INVOKING", True), ("LOADING_TO_RUN", True), (None, None)],
)
def test_a_sequencer_that_has_run_a_sequence_rests_in_ready_and_is_not_busy(state, busy):
    assert Flight(Api(state), None, 1.0).busy("wasmSeq1") is busy
