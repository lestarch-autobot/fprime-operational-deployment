import datetime as dt
import json

from fprime_operational_ground import archive, ops

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 31, 12, 0, tzinfo=UTC)


def at(hours: float) -> dt.datetime:
    return NOW - dt.timedelta(hours=hours)


def record(name, verdict, hours_ago, minutes=5):
    start = at(hours_ago)
    end = start + dt.timedelta(minutes=minutes)
    return {"pass": name, "verdict": verdict, "start": start.isoformat(), "end": end.isoformat(),
            "finished": (end + dt.timedelta(seconds=30)).isoformat()}


def context(tmp_path, records=(), **entries):
    path = tmp_path / "context.json"
    data = {"run_dir": "run", "plan": "pass-plan.json", "tables": "tables.json", "dictionary": "dict.json",
            "seq_dir": "seq", "known_warnings": "known.yml", **entries}
    path.write_text(json.dumps(data))
    made = ops.Context.load(path)
    made.run_dir.mkdir(exist_ok=True)
    for item in records:
        ops.append_record(made.run_dir, item)
    return made


def test_the_time_around_a_pass_that_did_not_pass_stays():
    records = [record("a", "pass", 40), record("b", "fail", 30), record("c", "missed", 29.8), record("d", "pass", 26)]
    (span,) = archive.kept(records)  # b and c are nearer than the margins: one time
    assert span == (at(30) - archive.MARGIN, at(29.8) + dt.timedelta(minutes=5, seconds=30) + archive.MARGIN)
    assert archive.spans_to_delete(records, None, at(24)) == [(None, span[0]), (span[1], at(24))]
    # Deleting goes on from where it ended, and not into a time that stays
    assert archive.spans_to_delete(records, at(35), at(24)) == [(at(35), span[0]), (span[1], at(24))]
    assert archive.spans_to_delete(records, at(29.9), at(24)) == [(span[1], at(24))]
    assert archive.spans_to_delete(records, at(27), at(24)) == [(at(27), at(24))]
    assert archive.spans_to_delete(records, None, at(29.9)) == [(None, span[0])]
    assert archive.spans_to_delete([], None, at(24)) == [(None, at(24))]


def test_times_are_given_to_yamcs_in_utc():
    west = dt.timezone(dt.timedelta(hours=-8))
    start, end = dt.datetime(2026, 12, 30, 0, 0, tzinfo=west), dt.datetime(2026, 12, 30, 2, 0, 0, 500000, tzinfo=west)
    made = archive.statements([(None, start), (start, end)])
    assert len(made) == 2 * len(archive.TABLES)
    assert made[0] == "delete from tm where gentime < '2026-12-30T08:00:00.000Z'"
    assert made[-1] == (
        "delete from cmdhist where gentime >= '2026-12-30T08:00:00.000Z' and gentime < '2026-12-30T10:00:00.500Z'"
    )


def test_only_the_named_tables_are_deleted_from(tmp_path):
    import pytest

    made = context(tmp_path, keep_archive_h=24, archive_tables=["events", "commands"])
    ran = []
    assert archive.prune(made, NOW, lambda _, statement: ran.append(statement.split()[2])) == 2
    assert ran == ["events", "cmdhist"]
    assert context(tmp_path).archive_tables == ops.ARCHIVE_TABLES == tuple(archive.TABLES)
    assert archive.prune(context(tmp_path, keep_archive_h=24, archive_tables=[]), NOW + dt.timedelta(days=1), None) == 0
    for wrong in (["tm"], ["events", "events"], "events"):
        with pytest.raises(ops.ContextError):
            context(tmp_path, archive_tables=wrong)


def test_rows_are_deleted_a_step_at_a_time_and_again_after_a_failure(tmp_path):
    made = context(tmp_path, [record("a", "fail", 30)], keep_archive_h=24)
    ran = []
    assert archive.prune(made, NOW, lambda _, statement: ran.append(statement)) == 2 * len(archive.TABLES)
    assert archive.prune(made, NOW + dt.timedelta(minutes=30), lambda *_: ran.append("early")) == 0
    count = len(ran)

    def down(*_):
        raise OSError("refused")

    later = NOW + dt.timedelta(hours=2)
    assert archive.prune(made, later, down) == 0  # nothing is marked as done
    assert archive.prune(made, later, lambda _, statement: ran.append(statement)) == len(archive.TABLES)
    assert ran[count] == "delete from tm where gentime >= '2026-12-30T12:00:00.000Z' and gentime < '2026-12-30T14:00:00.000Z'"
    assert archive.prune(context(tmp_path), later, down) == 0  # no keep_archive_h: the archive is left alone


def test_the_ground_is_started_again_when_large_and_at_most_daily(tmp_path):
    data = tmp_path / "yamcs-data"
    data.mkdir()
    (data / "log").write_bytes(b"x" * 3_000_000)
    assert 2.9 < archive.size_mb(data) < 3.2
    restarts = archive.Restarts(context(tmp_path, archive_restart_mb=2), data, NOW)
    assert not restarts(NOW + dt.timedelta(hours=23))
    assert restarts(NOW + dt.timedelta(hours=24))
    assert not restarts(NOW + dt.timedelta(hours=47))
    (data / "log").write_bytes(b"x")
    assert not restarts(NOW + dt.timedelta(hours=72))  # small again
    assert not archive.Restarts(context(tmp_path), data, NOW)(NOW + dt.timedelta(hours=72))
