import pytest
from fprime_operational_ground import retry


def run(answers, done=None, tries=5):
    sent, answers = [], list(answers)
    count = retry.attempt(
        "step", lambda: sent.append(1), lambda wait: answers.pop(0), 3.0, done, tries, log=lambda _: None
    )
    return count, len(sent)


def test_answered_first_time_sends_once():
    assert run([True]) == (1, 1)


def test_lost_answers_are_resent_until_answered():
    assert run([False, False, True]) == (3, 3)


def test_five_tries_then_it_fails():
    sent = []
    with pytest.raises(retry.RetriesExhausted, match="after 5 tries"):
        retry.attempt("step", lambda: sent.append(1), lambda wait: False, 3.0, log=lambda _: None)
    assert len(sent) == 5 == retry.TRIES
    assert issubclass(retry.RetriesExhausted, AssertionError)


def test_nothing_is_resent_once_the_first_copy_took_effect():
    assert run([False, False], done=lambda: True) == (1, 1)


def test_done_is_asked_before_every_resend():
    asked = []

    def done():
        asked.append(1)
        return len(asked) == 2

    assert run([False, False, False], done=done) == (2, 2)


def test_round_trip_is_light_time_both_ways_plus_delay_and_margin(tmp_path):
    profile = tmp_path / "link.yml"
    profile.write_text("uplink: {latency_s: 1.2, jitter_s: 0.01}\ndownlink: {latency_s: 1.2, jitter_s: 0.01}\n")
    expected = 2.42 + retry.SOFTWARE_DELAY_S + retry.MARGIN_S
    assert retry.round_trip_s(profile) == pytest.approx(expected)
    assert retry.round_trip_s(None) == retry.SOFTWARE_DELAY_S + retry.MARGIN_S


def test_at_least_one_try():
    with pytest.raises(ValueError):
        run([True], tries=0)
