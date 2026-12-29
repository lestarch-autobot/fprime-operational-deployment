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
    # The day before stays in the plan: a pass of it may still be to come, or to be put on record as missed
    assert days == [dt.date(2026, 12, 17), dt.date(2026, 12, 18), dt.date(2026, 12, 19), dt.date(2026, 12, 20)]
    before = loaded.plan.read_text()
    conduct.keep_planned(loaded, NOW + dt.timedelta(hours=3))  # still three days ahead: nothing to do
    assert loaded.plan.read_text() == before
    conduct.keep_planned(loaded, NOW + dt.timedelta(days=1))
    second, _ = opsplan.load_passes(loaded.plan)
    assert max(item["start"].astimezone(zone).date() for item in second) == dt.date(2026, 12, 21)
    kept = {item["name"]: item for item in first if item["start"].astimezone(zone).date() > dt.date(2026, 12, 18)}
    again = {item["name"]: item for item in second}
    assert kept and all(again[name] == item for name, item in kept.items())


def test_a_pass_added_by_hand_stays_until_its_day_leaves_the_plan(tmp_path):
    loaded = context(tmp_path, days=3, seed=7, timezone="America/Los_Angeles")
    conduct.keep_planned(loaded, NOW)
    document = json.loads(loaded.plan.read_text())
    document["passes"].append({"name": "2026-12-18-morning-extra", "kind": "morning", "loop": "closed",
                               "start": "2026-12-18T15:40:00-08:00", "end": "2026-12-18T15:52:00-08:00"})
    loaded.plan.write_text(json.dumps(document))
    opsplan.extend_plan(loaded.plan, dt.date(2026, 12, 18), 3, 7, "America/Los_Angeles")
    names = [item["name"] for item in opsplan.load_passes(loaded.plan)[0]]
    assert "2026-12-18-morning-extra" in names and len(names) == len(set(names))
    opsplan.extend_plan(loaded.plan, dt.date(2026, 12, 19), 3, 7, "America/Los_Angeles")  # the day before stays
    assert "2026-12-18-morning-extra" in [item["name"] for item in opsplan.load_passes(loaded.plan)[0]]
    opsplan.extend_plan(loaded.plan, dt.date(2026, 12, 20), 3, 7, "America/Los_Angeles")
    names = [item["name"] for item in opsplan.load_passes(loaded.plan)[0]]
    assert "2026-12-18-morning-extra" not in names and not [name for name in names if name < "2026-12-19"]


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
    assert summary["verdict"] == "fail" and summary["failures"] == [
        "b: the flight software restarted (start count 3 to 4)", "b: fail", "m: missed"]
    assert (summary["passes"], summary["passed"], summary["failed"], summary["missed"]) == (3, 1, 1, 1)
    assert summary["restarts"] == 1 and summary["events"] == {"WARNING_HI X (recorded)": 3}
    written = report.write(tmp_path)
    assert written["verdict"] == "fail" and "| b | short | open | fail | 1 |" in (tmp_path / "summary.md").read_text()


def test_the_report_fails_when_the_conductor_is_silent(tmp_path):
    assert report.build(tmp_path, NOW, stale_after_s=3600)["failures"] == ["no conductor and no pass on record"]
    ops.store_json(tmp_path / "conductor.json", {"first_start": "2026-12-18T11:30:00+00:00"})
    assert report.build(tmp_path, NOW, stale_after_s=3600)["verdict"] == "pass"  # started, first pass to come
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


def test_a_restart_alone_fails_the_report_and_a_stopped_test_does_not(tmp_path):
    ops.append_record(tmp_path, record("a", "pass", "2026-12-18T10:11:00+00:00", boot_count=4, boot_count_before=3))
    assert report.build(tmp_path, NOW)["failures"] == ["a: the flight software restarted (start count 3 to 4)"]
    other = tmp_path / "other"
    ops.append_record(other, record("s", "stopped", "2026-12-18T10:11:00+00:00"))
    assert report.build(other, NOW)["failures"] == ["no pass has been judged"]
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"passes": [{"name": "m", "kind": "morning", "end": "2026-12-19T08:00:00+00:00"}]}))
    assert report.build(other, NOW, plan=plan)["verdict"] == "pass"  # the first morning test is still to come
    ops.append_record(other, record("t", "pass", "2026-12-18T11:11:00+00:00"))
    assert report.build(other, NOW)["verdict"] == "pass"


def test_a_pass_that_ended_without_a_record_fails_the_report(tmp_path):
    plan = tmp_path / "pass-plan.json"
    plan.write_text(json.dumps({"pass_plan": 1, "timezone": "UTC", "passes": [
        {"name": "before", "kind": "short", "start": "2026-12-18T08:00:00+00:00", "end": "2026-12-18T08:30:00+00:00"},
        {"name": "gone", "kind": "short", "start": "2026-12-18T10:00:00+00:00", "end": "2026-12-18T10:30:00+00:00"},
        {"name": "now", "kind": "short", "start": "2026-12-18T11:30:00+00:00", "end": "2026-12-18T11:55:00+00:00"},
        {"name": "later", "kind": "evening", "start": "2026-12-18T20:00:00+00:00", "end": "2026-12-18T21:00:00+00:00"},
    ]}))
    assert report.build(tmp_path, NOW, plan=plan)["verdict"] == "pass"  # no conductor yet: nothing was its to run
    ops.store_json(tmp_path / "conductor.json", {"first_start": "2026-12-18T09:00:00+00:00"})
    assert report.build(tmp_path, NOW, plan=plan)["failures"] == ["gone: ended without a record"]
    ops.append_record(tmp_path, record("gone", "stopped", "2026-12-18T10:10:00+00:00"))
    assert report.build(tmp_path, NOW, plan=plan)["failures"] == [
        "gone: ended without a record", "no pass has been judged"]
    ops.append_record(tmp_path, record("gone", "pass", "2026-12-18T10:31:00+00:00"))
    assert report.build(tmp_path, NOW, plan=plan)["verdict"] == "pass"
    # The plan the conductor named is the default, and one that cannot be read is a failure, not a pass
    ops.store_json(tmp_path / "conductor.json", {"first_start": "2026-12-18T07:00:00+00:00", "plan": str(plan)})
    assert report.build(tmp_path, NOW)["failures"] == ["before: ended without a record"]
    plan.unlink()
    assert "cannot be read" in report.build(tmp_path, NOW)["failures"][0]


def test_a_conductor_stopped_on_purpose_is_stated_and_not_failed_for_its_silence(tmp_path):
    plan = tmp_path / "pass-plan.json"
    plan.write_text(json.dumps({"pass_plan": 1, "timezone": "UTC", "passes": [
        {"name": "a", "kind": "short", "start": "2026-12-18T08:00:00+00:00", "end": "2026-12-18T08:30:00+00:00"},
        {"name": "b", "kind": "short", "start": "2026-12-18T10:00:00+00:00", "end": "2026-12-18T10:30:00+00:00"},
    ]}))
    ops.store_json(tmp_path / "conductor.json", {"first_start": "2026-12-18T07:00:00+00:00", "plan": str(plan),
                                                  "stopped": "2026-12-18T09:00:00+00:00"})
    ops.append_record(tmp_path, record("a", "pass", "2026-12-18T08:31:00+00:00"))
    summary = report.build(tmp_path, NOW, stale_after_s=60)
    assert summary["verdict"] == "pass" and summary["conductor_stopped"] == "2026-12-18T09:00:00+00:00"
    report.write(tmp_path)
    assert "The conductor was stopped at" in (tmp_path / "summary.md").read_text()


def test_a_record_line_cut_short_is_dropped_and_the_next_record_starts_a_line(tmp_path):
    ops.append_record(tmp_path, record("a", "pass", "2026-12-18T10:11:00+00:00"))
    with (tmp_path / "passes.jsonl").open("a") as stream:
        stream.write('{"pass": "b", "verd')
    assert [item["pass"] for item in ops.read_records(tmp_path)] == ["a"]
    ops.append_record(tmp_path, record("c", "pass", "2026-12-18T12:11:00+00:00"))
    with pytest.raises(ValueError):  # damage that is not at the end is not passed over
        ops.read_records(tmp_path)


def test_the_conductor_records_missed_passes_only_from_its_first_start(tmp_path, monkeypatch):
    loaded = context(tmp_path, generate=False)
    loaded.plan.write_text(json.dumps({"pass_plan": 1, "timezone": "UTC", "passes": [
        {"name": "old", "kind": "short", "start": "2026-12-18T08:00:00+00:00", "end": "2026-12-18T08:30:00+00:00",
         "loop": "open"},
        {"name": "down", "kind": "short", "start": "2026-12-18T10:00:00+00:00", "end": "2026-12-18T10:30:00+00:00",
         "loop": "open"},
        {"name": "next", "kind": "evening", "start": "2026-12-18T12:00:10+00:00", "end": "2026-12-18T12:30:00+00:00",
         "loop": "open"},
    ]}))
    ops.store_json(loaded.run_dir / "conductor.json", {"first_start": "2026-12-18T09:00:00+00:00"})
    clock = [NOW]
    monkeypatch.setattr(conduct, "utc_now", lambda: clock[0])
    monkeypatch.setattr(conduct, "load_plan", lambda context: None)
    monkeypatch.setattr(conduct.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + dt.timedelta(seconds=s)))
    ran = []

    def run_test(path, context, tests, item, stop):
        ran.append(item["name"])
        clock[0] = item["end"] + dt.timedelta(seconds=60)
        return {**conduct.missed(item, clock[0]), "verdict": "pass", "ran": clock[0].isoformat()}

    monkeypatch.setattr(conduct, "run_test", run_test)
    assert conduct.run(tmp_path / "context.json", tmp_path, None, once=True) == 0
    # No morning test has run in this run: the data pass is not run and not judged
    assert ran == []
    assert [(item["pass"], item["verdict"]) for item in ops.read_records(loaded.run_dir)] == [
        ("down", "missed"), ("next", "waiting")]
    assert ops.load_json(loaded.run_dir / "conductor.json", {})["plan"] == str(loaded.plan)


def conducted(tmp_path, monkeypatch, verdicts):
    """Run the conductor over a morning and an evening pass; `verdicts` gives the verdict of each test run."""
    loaded = context(tmp_path, generate=False)
    loaded.plan.write_text(json.dumps({"pass_plan": 1, "timezone": "UTC", "passes": [
        {"name": "m", "kind": "morning", "start": "2026-12-18T12:10:00+00:00", "end": "2026-12-18T12:20:00+00:00",
         "loop": "open"},
        {"name": "e", "kind": "evening", "start": "2026-12-18T13:00:00+00:00", "end": "2026-12-18T13:30:00+00:00",
         "loop": "open"},
    ]}))
    clock = [NOW]
    monkeypatch.setattr(conduct, "utc_now", lambda: clock[0])
    monkeypatch.setattr(conduct, "load_plan", lambda context: None)
    monkeypatch.setattr(conduct.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + dt.timedelta(seconds=s)))
    ran, verdicts = [], list(verdicts)

    def run_test(path, context, tests, item, stop):
        ran.append(item["name"])
        clock[0] += dt.timedelta(seconds=60)
        return {**conduct.missed(item, clock[0]), "verdict": verdicts.pop(0)}

    monkeypatch.setattr(conduct, "run_test", run_test)
    assert conduct.run(tmp_path / "context.json", tmp_path, None, once=True) == 0
    assert "stopped" not in ops.load_json(loaded.run_dir / "conductor.json", {})
    return ran, [(item["pass"], item["verdict"]) for item in ops.read_records(loaded.run_dir)]


def test_data_passes_are_run_once_a_morning_test_has_run(tmp_path, monkeypatch):
    assert conducted(tmp_path, monkeypatch, ["pass", "pass"]) == (["m", "e"], [("m", "pass"), ("e", "pass")])


def test_a_stopped_test_is_run_again_while_its_pass_lasts(tmp_path, monkeypatch):
    ran, records = conducted(tmp_path, monkeypatch, ["stopped", "pass", "pass"])
    assert ran == ["m", "m", "e"]
    assert records == [("m", "stopped"), ("m", "pass"), ("e", "pass")]


def test_an_allowed_warning_must_be_a_warning_hi_of_the_dictionary():
    from fprime_operational_ground import scan

    table = {1: ("A.b.Warn", "WARNING_HI"), 2: ("A.b.Fatal", "FATAL")}
    scan.check_allowed({"A.b.Warn": "https://x/1"}, table)
    for name in ("A.b.Fatal", "A.b.Wran"):
        with pytest.raises(scan.ScanError, match=name):
            scan.check_allowed({name: "https://x/1"}, table)


def test_a_stop_ends_the_test_in_progress_and_its_record_says_stopped(tmp_path, monkeypatch):
    loaded = context(tmp_path)
    monkeypatch.setattr(conduct, "pytest_command", lambda *_: ["sleep", "60"])
    record = conduct.run_test(tmp_path / "context.json", loaded, tmp_path, passes()[0], [True])
    assert record["verdict"] == "stopped" and record["exit_code"] != 0
    monkeypatch.setattr(conduct, "pytest_command", lambda *_: ["false"])
    assert conduct.run_test(tmp_path / "context.json", loaded, tmp_path, passes()[0], [])["verdict"] == "fail"


def test_a_yamcs_that_already_answers_is_not_used(tmp_path, monkeypatch):
    import contextlib

    monkeypatch.setattr(conduct.urllib.request, "urlopen", lambda *_, **__: contextlib.nullcontext())
    monkeypatch.setattr(conduct.subprocess, "Popen", lambda *_, **__: pytest.fail("started fprime-yamcs"))
    with pytest.raises(ops.ContextError, match="already answers"):
        conduct.start_yamcs(tmp_path / "fprime-gds.yml", context(tmp_path))
