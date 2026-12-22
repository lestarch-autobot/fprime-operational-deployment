import datetime as dt
import json
import sys
from zoneinfo import ZoneInfo

import pytest
from fprime_operational_ground import conduct, ops, opsplan, wakeplan

ZONE = "America/Los_Angeles"
EPOCH = dt.datetime(2026, 12, 22, 12, 0, tzinfo=ZoneInfo(ZONE))


def run(tmp_path, days=8, **entries):
    plan, activities = wakeplan.generate(EPOCH, days, 7, ZONE)
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    (tmp_path / "activities.json").write_text(json.dumps(activities), encoding="utf-8")
    data = {"run_dir": "run", "plan": "plan.json", "activities": "activities.json", "tables": "tables.json",
            "dictionary": "d.json", "seq_dir": "seq", "known_warnings": "w.yml", "generate": False,
            "horizon_h": 12, "collect_at": [], "timezone": ZONE, "morning_downlink": True,
            "power_on": ["on"], "power_off": ["off"], **entries}
    (tmp_path / "context.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "run").mkdir(exist_ok=True)
    return ops.Context.load(tmp_path / "context.json")


def morning(context, index, state=None):
    passes, zone = opsplan.load_passes(context.plan)
    item = [p for p in passes if p["kind"] == "morning"][index]
    now = int(item["start"].timestamp()) + 5
    return opsplan.plan_morning(
        context.plan, state or context.tables, item["start"].astimezone(zone).date(), context.days, [],
        context.timing(), now, context.bursts, context.sequence_dir, opsplan.load_activities(context.activities),
        int(context.horizon_h * 3600), context.awake(), context.morning_downlink,
    ), now


def test_a_day_has_a_morning_and_an_evening_pass_four_hours_apart_and_fits_in_six_hours(tmp_path):
    context = run(tmp_path)
    passes, _ = opsplan.load_passes(context.plan)
    extra = opsplan.load_activities(context.activities)
    assert len(passes) == 24 and len(extra) == 16
    for index in range(8):
        first, both, last = passes[3 * index: 3 * index + 3]
        assert [first["kind"], both["kind"], last["kind"]] == ["morning", "short", "evening"]
        assert abs((last["start"] - first["start"]).total_seconds() - 4 * 3600) <= 300
        origin = EPOCH + dt.timedelta(hours=6 * index)
        assert origin <= first["start"] and last["end"] <= origin + dt.timedelta(hours=5)
        alone, inside = extra[2 * index: 2 * index + 2]
        assert (alone["end"] - alone["start"]).total_seconds() == 900
        assert not any(p["start"] < alone["end"] and alone["start"] < p["end"] for p in passes)
        assert both["start"] < inside["start"] and inside["end"] < both["end"]


def test_the_device_is_on_only_around_passes_and_activities(tmp_path):
    context = run(tmp_path, days=1)
    windows = context.awake()
    assert len(windows) == 4  # morning, photos, pass with photos, evening
    passes, _ = opsplan.load_passes(context.plan)
    assert windows[0] == (passes[0]["start"] - dt.timedelta(seconds=90), passes[0]["end"] + dt.timedelta(seconds=30))
    assert sum((end - start).total_seconds() for start, end in windows) < 1.5 * 3600
    assert conduct.wanted_on(context, passes[0]["start"])
    assert not conduct.wanted_on(context, passes[0]["end"] + dt.timedelta(minutes=5))


def test_a_morning_writes_twelve_hours_of_rows_all_due_while_the_device_is_on(tmp_path):
    context = run(tmp_path)
    (_, writes, _, _), now = morning(context, 0)
    spans = [(start.timestamp(), end.timestamp()) for start, end in context.awake()]
    assert all(now < item.due < now + 14 * 3600 for _, item in writes)  # a pass begun inside the horizon gets all its rows
    assert all(any(start <= item.due < end for start, end in spans) for _, item in writes)
    by_table = {table: [item for _, item in writes if item.table == table] for table in opsplan.TABLES}
    assert [item.name for item in by_table["collect"]] == ["d000-photos", "d000-midday-photos", "d001-photos", "d001-midday-photos"]
    assert {item.file for item in by_table["collect"]} == {"uplink/photos.wasm"}
    # this morning's end, then two passes, the three of the next day and the morning after; the morning sends data
    names = [item.name for item in by_table["pass"] if "burst" not in item.name]
    assert names[0] == "d000-morning-end" and names[-1] == "d002-morning-end" and len(names) == 13
    start = next(item for item in by_table["pass"] if item.name == "d001-morning-start")
    assert start.file == "uplink/pass_start.wasm"
    assert len(by_table["pass"]) <= 19


def test_the_table_never_fills_over_many_short_days(tmp_path):
    context = run(tmp_path, days=40)
    state = None
    for index in range(40):
        (_, writes, held, _), _ = morning(context, index, state)
        opsplan.store_state(tmp_path / "held.json", held)
        state = tmp_path / "held.json"
        assert writes


def test_an_activity_file_of_another_shape_is_refused(tmp_path):
    path = tmp_path / "a.json"
    path.write_text(json.dumps([{"name": "a", "start": "2026-12-22T12:00:00+00:00", "end": "2026-12-22T11:00:00+00:00"}]))
    with pytest.raises(opsplan.PlanError):
        opsplan.load_activities(path)
    path.write_text(json.dumps([{"name": "a", "start": "2026-12-22T12:00:00+00:00", "end": "2026-12-22T13:00:00+00:00",
                                 "sequence": "../x.wasm"}]))
    with pytest.raises(opsplan.PlanError):
        opsplan.load_activities(path)


def test_power_is_given_with_both_commands_or_none(tmp_path):
    with pytest.raises(ops.ContextError):
        run(tmp_path, power_off=None)
    assert not run(tmp_path, power_on=None, power_off=None).wakes


def test_the_switch_is_recorded_and_a_failed_command_says_so(tmp_path):
    context = run(tmp_path, power_on=[sys.executable, "-c", "print('on')"], power_off=[sys.executable, "-c", "raise SystemExit(3)"])
    assert conduct.switch(context, True, EPOCH)
    assert not conduct.switch(context, False, EPOCH)
    lines = [json.loads(line) for line in (context.run_dir / conduct.POWER_LOG).read_text().splitlines()]
    assert [(line["power"], line["exit_code"]) for line in lines] == [("on", 0), ("off", 3)]
