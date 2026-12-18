import datetime as dt
import json

import pytest
from fprime_operational_ground import conduct, ops, opsplan, report

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


def context(tmp_path, **entries):
    path = tmp_path / "context.json"
    data = {"run_dir": "run", "plan": "pass-plan.json", "tables": "tables.json", "dictionary": "dict.json",
            "seq_dir": "seq", "known_warnings": "known.yml", **entries}
    path.write_text(json.dumps(data))
    return ops.Context.load(path)


def test_context_resolves_paths_and_refuses_unknown_entries(tmp_path):
    loaded = context(tmp_path, days=4, collect_at=["09:30"])
    assert loaded.run_dir == tmp_path / "run" and loaded.link_config is None
    assert loaded.collect_times() == [dt.time(9, 30)] and loaded.days == 4
    with pytest.raises(ops.ContextError, match="unknown"):
        context(tmp_path, typo=1)
    with pytest.raises(ops.ContextError, match="days"):
        context(tmp_path, days=0)


def test_the_plan_is_kept_days_ahead_and_planned_days_do_not_change(tmp_path):
    loaded = context(tmp_path, days=3, seed=7, timezone="America/Los_Angeles")
    conduct.keep_planned(loaded, NOW)
    first, zone = opsplan.load_passes(loaded.plan)
    days = sorted({item["start"].astimezone(zone).date() for item in first})
    assert days == [dt.date(2026, 12, 18), dt.date(2026, 12, 19), dt.date(2026, 12, 20)]
    before = loaded.plan.read_text()
    conduct.keep_planned(loaded, NOW + dt.timedelta(hours=3))  # still three days ahead: nothing to do
    assert loaded.plan.read_text() == before
    conduct.keep_planned(loaded, NOW + dt.timedelta(days=1))
    second, _ = opsplan.load_passes(loaded.plan)
    assert max(item["start"].astimezone(zone).date() for item in second) == dt.date(2026, 12, 21)
    kept = {item["name"]: item for item in first if item["start"].astimezone(zone).date() > dt.date(2026, 12, 18)}
    again = {item["name"]: item for item in second}
    assert kept and all(again[name] == item for name, item in kept.items())


def test_a_plan_written_by_hand_is_left_alone(tmp_path):
    loaded = context(tmp_path, generate=False)
    conduct.keep_planned(loaded, NOW)
    assert not loaded.plan.exists()


def passes():
    def one(name, kind, start, minutes):
        begin = NOW + dt.timedelta(minutes=start)
        return {"name": name, "kind": kind, "start": begin, "end": begin + dt.timedelta(minutes=minutes),
                "loop": "open", "radio_end": None}

    return [one("m", "morning", -60, 10), one("s", "short", -5, 10), one("e", "evening", 60, 20)]


def test_next_pass_skips_what_ran_and_what_ended():
    assert ops.next_pass(passes(), set(), NOW)["name"] == "s"  # in progress: still worth running
    assert ops.next_pass(passes(), {"s"}, NOW)["name"] == "e"
    assert ops.next_pass(passes(), {"s", "e"}, NOW) is None


def test_the_link_is_lost_at_the_radio_stop():
    item = passes()[2]
    assert ops.link_stop(item) == item["end"]
    item["radio_end"] = item["end"] - dt.timedelta(minutes=5)
    assert ops.link_stop(item) == item["radio_end"]


def test_the_test_of_a_pass_follows_its_kind(tmp_path):
    loaded = context(tmp_path)
    morning = conduct.pytest_command(tmp_path / "context.json", loaded, tmp_path, passes()[0])
    short = conduct.pytest_command(tmp_path / "context.json", loaded, tmp_path, passes()[1])
    assert str(tmp_path / "test_morning.py") in morning and str(tmp_path / "test_pass.py") in short
    assert "-x" in morning and "-x" not in short and morning[morning.index("--ops-pass") + 1] == "m"
    assert morning[morning.index("--data-transport-selection") + 1] == "yamcs"
    assert conduct.lead_s(loaded, passes()[0]) == loaded.morning_lead_s
    assert conduct.lead_s(loaded, passes()[1]) == loaded.pass_lead_s


def record(name, verdict, finished, **observed):
    return {"pass": name, "kind": "short", "loop": "open", "start": "2026-12-18T10:00:00+00:00",
            "end": "2026-12-18T10:10:00+00:00", "ran": finished, "finished": finished, "verdict": verdict,
            "exit_code": 0, "observed": observed or None}


def test_the_report_fails_on_a_failed_or_missed_pass(tmp_path):
    ops.append_record(tmp_path, record("a", "pass", "2026-12-18T10:11:00+00:00", files=4, boot_count=3,
                                       boot_count_before=3, events={"WARNING_HI X (recorded)": 2}))
    summary = report.build(tmp_path, NOW)
    assert summary["verdict"] == "pass" and summary["files"] == 4 and summary["restarts"] == 0
    ops.append_record(tmp_path, record("b", "fail", "2026-12-18T11:11:00+00:00", files=1, boot_count=4,
                                       boot_count_before=3, events={"WARNING_HI X (recorded)": 1}))
    ops.append_record(tmp_path, conduct.missed(passes()[0], NOW))
    summary = report.build(tmp_path, NOW)
    assert summary["verdict"] == "fail" and summary["failures"] == ["b: fail", "m: missed"]
    assert (summary["passes"], summary["passed"], summary["failed"], summary["missed"]) == (3, 1, 1, 1)
    assert summary["restarts"] == 1 and summary["events"] == {"WARNING_HI X (recorded)": 3}
    written = report.write(tmp_path)
    assert written["verdict"] == "fail" and "| b | short | open | fail | 1 |" in (tmp_path / "summary.md").read_text()


def test_the_report_fails_when_the_conductor_is_silent(tmp_path):
    assert report.build(tmp_path, NOW, stale_after_s=3600)["failures"] == ["no pass on record"]
    ops.append_record(tmp_path, record("a", "pass", "2026-12-18T02:00:00+00:00"))
    assert report.build(tmp_path, NOW)["verdict"] == "pass"
    assert "conductor silent" in report.build(tmp_path, NOW, stale_after_s=8 * 3600)["failures"][0]
    assert report.build(tmp_path, NOW, stale_after_s=12 * 3600)["verdict"] == "pass"


def test_morning_sources_are_one_per_table_each_saved():
    writes = [(1, opsplan.Activity("pass", "p-start", 1000, "pass_start.wasm")),
              (0, opsplan.Activity("collect", "c", 2000, "timelapse.wasm"))]
    sources = opsplan.sources_by_table(writes, "day")
    assert list(sources) == ["pass", "collect"]
    assert "seqScheduler.SAVE_TABLE" in sources["pass"] and "collectScheduler" not in sources["pass"]
    assert "collectScheduler.SAVE_TABLE" in sources["collect"] and "seqScheduler" not in sources["collect"]
    assert list(opsplan.sources_by_table(writes[:1], "day")) == ["pass"]
