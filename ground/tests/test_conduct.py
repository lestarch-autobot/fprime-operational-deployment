import datetime as dt
import json
from pathlib import Path

import pytest
from fprime_operational_ground import conduct, ops, opsplan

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


def test_morning_sources_are_one_per_table_each_saved():
    writes = [(1, opsplan.Activity("pass", "p-start", 1000, "pass_start.wasm")),
              (0, opsplan.Activity("collect", "c", 2000, "timelapse.wasm"))]
    sources = opsplan.sources_by_table(writes, "day")
    assert list(sources) == ["pass", "collect"]
    assert "seqScheduler.SAVE_TABLE" in sources["pass"] and "collectScheduler" not in sources["pass"]
    assert "collectScheduler.SAVE_TABLE" in sources["collect"] and "seqScheduler" not in sources["collect"]
    assert list(opsplan.sources_by_table(writes[:1], "day")) == ["pass"]


def test_an_allowed_warning_must_be_a_warning_hi_of_the_dictionary():
    from fprime_operational_ground import scan

    table = {1: ("A.b.Warn", "WARNING_HI"), 2: ("A.b.Fatal", "FATAL")}
    scan.check_allowed({"A.b.Warn": "https://x/1"}, table)
    for name in ("A.b.Fatal", "A.b.Wran"):
        with pytest.raises(scan.ScanError, match=name):
            scan.check_allowed({name: "https://x/1"}, table)


PLAN = {"pass_plan": 1, "timezone": "UTC", "passes": [
    {"name": "m", "kind": "morning", "start": "2026-12-18T12:10:00+00:00", "end": "2026-12-18T12:20:00+00:00",
     "loop": "open"},
    {"name": "e", "kind": "evening", "start": "2026-12-18T13:00:00+00:00", "end": "2026-12-18T13:30:00+00:00",
     "loop": "open", "disturbance": "kill"},
]}


def test_the_run_of_a_context_is_one_the_emulator_conducts(tmp_path):
    """The ground, the tests, the record and the disturbances of this deployment, as the conductor takes them"""
    (tmp_path / "known.yml").write_text("[]")
    (tmp_path / "trends.yml").write_text("[]")
    loaded = context(
        tmp_path, generate=False, sample=["{here}/sample.sh"], trend_rules="trends.yml", test_timeout_s=600,
        disturbances={"kill": {"command": ["{here}/kill.sh"], "at_fraction": 0.5, "restarts": True}},
    )
    loaded.plan.write_text(json.dumps(PLAN))
    run = conduct.the_run(tmp_path / "context.json", tmp_path / "ops", tmp_path / "fprime-gds.yml")
    assert run.run_dir == loaded.run_dir and run.plan == loaded.plan and not run.endless
    assert run.ground.command == ("fprime-yamcs", "-c", str(tmp_path / "fprime-gds.yml"), "--skip-browser-open")
    assert run.ground.ready_url == "http://localhost:8090/api/instances/fprime-project"
    assert run.planning_kinds == {"morning"} and run.known_issues == tmp_path / "known.yml"
    assert run.sample == (f"{tmp_path}/sample.sh",) and run.trend_rules == tmp_path / "trends.yml"
    assert run.test_timeout_s == 600
    kill = run.disturbances["kill"]
    assert kill.command == (f"{tmp_path}/kill.sh",) and kill.restarts and kill.at_fraction == 0.5
    morning, evening = opsplan.load_passes(loaded.plan)[0]
    assert evening["disturbance"] == "kill" and morning["disturbance"] is None
    assert run.lead_s(morning) == loaded.morning_lead_s
    assert "test_morning.py" in " ".join(run.test_command(morning))
    assert run.junit(evening) == loaded.results / "e.xml" and run.observed(evening) == loaded.results / "e.json"
    assert conduct.the_run(tmp_path / "context.json", tmp_path, None).ground is None
    with pytest.raises(ops.ContextError, match="disturbances"):
        context(tmp_path, disturbances={"kill": {"comand": ["x"]}})


def test_stress_rules_keep_the_plan_and_need_generate_false(tmp_path):
    with pytest.raises(ops.ContextError, match="generate must be false"):
        context(tmp_path, stress="stress.yml")
    (tmp_path / "stress.yml").write_text(
        "epoch: 2026-12-18T12:00:00+00:00\ntimezone: UTC\nseed: 1\n"
        "planning: {kind: morning, length_s: [300, 400], gap_s: 600, cost: 5}\n"
        "data: {kind: short, length_s: [200, 400], gap_s: [600, 900], cost: 2}\n"
    )
    loaded = context(tmp_path, stress="stress.yml", generate=False)
    run = conduct.the_run(tmp_path / "context.json", tmp_path, None)
    assert run.endless
    run.keep_planned(NOW)
    passes, _ = opsplan.load_passes(loaded.plan)
    assert passes[0]["kind"] == "morning" and {item["kind"] for item in passes[1:]} <= {"short", "morning"}


def test_the_conductor_runs_a_morning_and_then_its_passes(tmp_path, monkeypatch):
    loaded = context(tmp_path, generate=False, control=None)
    (tmp_path / "known.yml").write_text("[]")
    soon = dt.datetime.now(UTC) + dt.timedelta(seconds=1)
    plan = {"pass_plan": 1, "timezone": "UTC", "passes": [
        {"name": name, "kind": kind, "loop": "open", "start": (soon + dt.timedelta(seconds=at)).isoformat(),
         "end": (soon + dt.timedelta(seconds=at + 1)).isoformat()}
        for name, kind, at in (("m", "morning", 0), ("e", "evening", 2))
    ]}
    loaded.plan.write_text(json.dumps(plan))
    monkeypatch.setattr(conduct, "pytest_command", lambda *_: ["true"])
    monkeypatch.setattr(conduct, "lead_s", lambda *_: 0)
    assert conduct.run(tmp_path / "context.json", tmp_path, None, once=True) == 0
    assert [(item["pass"], item["verdict"]) for item in ops.read_records(loaded.run_dir)] == [
        ("m", "pass"), ("e", "pass")]
    assert (loaded.run_dir / "summary.md").exists()


def test_a_tidy_follows_each_morning_pass_that_leaves_it_room():
    start = dt.datetime(2026, 12, 18, 12, 0, tzinfo=UTC)

    def item(name, kind, minutes):
        at = start + dt.timedelta(minutes=minutes)
        return {"name": name, "kind": kind, "start": at, "end": at + dt.timedelta(minutes=5)}

    plan = [item("m1", "morning", 0), item("s1", "short", 15), item("m2", "morning", 60), item("s2", "short", 67)]
    assert opsplan.tidy_activities(plan, None) == []
    (tidy,) = opsplan.tidy_activities(plan, 120)  # s2 opens 2 min after m2 ends: no room
    assert tidy["name"] == "m1-tidy" and tidy["sequence"] == "ops_tidy.wasm"
    assert tidy["start"] == start + dt.timedelta(minutes=7)


SOAK = Path(__file__).resolve().parents[2] / "Operational" / "OperationalDeployment" / "soak"


def test_the_shipped_stress_context_loads_and_its_disturbances_have_commands():
    loaded = ops.Context.load(SOAK / "stress-context.json")
    assert loaded.stress == SOAK / "stress.yml" and loaded.trend_rules == SOAK / "trends.yml"
    assert set(loaded.disturbances) == {"kill", "loss"} and loaded.disturbances["kill"]["restarts"]
    assert loaded.disturbances["kill"]["command"] == (str(SOAK / "kill.sh"),)


def test_a_disturbance_of_the_rules_without_a_command_is_refused(tmp_path):
    (tmp_path / "stress.yml").write_text(
        "epoch: 2026-12-18T12:00:00+00:00\ntimezone: UTC\nseed: 1\n"
        "planning: {kind: morning, length_s: [300, 400], gap_s: 600, cost: 5}\n"
        "data: {kind: short, length_s: [200, 400], gap_s: [600, 900], cost: 2}\n"
        "disturbances: {none: {weight: 8}, kill: {every_blocks: 2}}\n"
    )
    context(tmp_path, stress="stress.yml", generate=False)
    with pytest.raises(ops.ContextError, match="kill"):
        conduct.the_run(tmp_path / "context.json", tmp_path, None)


@pytest.mark.parametrize("entry", [{"tidy_delay_s": -5}, {"tidy_delay_s": "120"}, {"test_timeout_s": 0},
                                   {"disturbances": {"kill": {"command": ["k"], "at_fraction": 7}}},
                                   {"disturbances": {"kill": {"command": ["k"], "restarts": "no"}}}])
def test_a_context_entry_of_the_soak_out_of_range_is_refused(tmp_path, entry):
    with pytest.raises(ops.ContextError):
        context(tmp_path, **entry)


def test_the_soak_report_of_a_window_is_printed_and_judged(tmp_path, capsys):
    """soak-report on a run with one passed pass: the window report, and nothing left for the next window"""
    from fprime_operational_ground import cli

    loaded = context(tmp_path)
    (tmp_path / "known.yml").write_text("[]\n")
    ops.append_record(loaded.run_dir, {"pass": "p1", "kind": "short", "loop": 0, "verdict": "pass", "failures": [],
                                       "start": NOW.isoformat(), "end": NOW.isoformat(), "finished": NOW.isoformat()})
    assert cli.main(["soak-report", str(tmp_path / "context.json"), "--window"]) == 0
    assert "p1" in capsys.readouterr().out
    assert (loaded.run_dir / "judged.json").is_file()


def test_ground_logs_of_passes_that_passed_long_ago_are_deleted(tmp_path):
    import os

    made = context(tmp_path, keep_results_h=48)
    made.results.mkdir(parents=True)
    old = (NOW - dt.timedelta(hours=49)).timestamp()
    for name, verdict, stamp in (("p1", "pass", old), ("p2", "fail", old), ("p3", "pass", NOW.timestamp())):
        (made.results / f"{name}-gds").mkdir()
        (made.results / f"{name}.json").write_text("{}")
        os.utime(made.results / f"{name}-gds", (stamp, stamp))
        with (made.run_dir / "passes.jsonl").open("a") as record:
            record.write(json.dumps({"pass": name, "verdict": verdict}) + "\n")
    (made.results / "p4-gds").mkdir()  # no record: the conductor went down in it
    os.utime(made.results / "p4-gds", (old, old))
    conduct.prune_results(made, NOW)
    assert sorted(path.name for path in made.results.iterdir()) == [
        "p1.json", "p2-gds", "p2.json", "p3-gds", "p3.json", "p4-gds"
    ]
    kept = context(tmp_path)  # no keep_results_h: nothing is deleted
    conduct.prune_results(kept, NOW + dt.timedelta(days=30))
    assert (made.results / "p3-gds").is_dir()


@pytest.mark.parametrize("stress", [False, True])
def test_the_conductor_tidies_at_each_tick_and_starts_a_large_ground_again(tmp_path, monkeypatch, stress):
    (tmp_path / "known.yml").write_text("[]")
    entries = {"generate": False}
    if stress:
        shipped = Path(__file__).parents[2] / "Operational/OperationalDeployment/soak"
        stress_context = json.loads((shipped / "stress-context.json").read_text())
        entries.update(stress=str(shipped / stress_context["stress"]), disturbances=stress_context["disturbances"])
    loaded = context(tmp_path, **entries)
    loaded.plan.write_text(json.dumps(PLAN))
    tidied = []
    monkeypatch.setattr(conduct, "tidy", lambda _, now: tidied.append(now))
    run = conduct.the_run(tmp_path / "context.json", tmp_path, tmp_path / "fprime-gds.yml")
    run.keep_planned(NOW)
    assert tidied == [NOW]
    assert run.restart_ground.data_dir == tmp_path / "yamcs-data"
    assert conduct.the_run(tmp_path / "context.json", tmp_path, None).restart_ground is None
    pruned = []
    monkeypatch.undo()
    monkeypatch.setattr(conduct.archive, "prune", lambda _, now: pruned.append(now))
    conduct.tidy(loaded, NOW)
    assert pruned == [NOW]
