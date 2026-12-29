import datetime as dt
import json
from zoneinfo import ZoneInfo

import pytest
import yaml

from fprime_operational_ground import opsplan

ZONE = ZoneInfo("America/Los_Angeles")
NINE = [dt.time(9, 0)]
TIMING = opsplan.Timing()


def _plan(tmp_path, days=4, shorts=1):
    passes = []
    for offset in range(days):
        day = dt.date(2026, 12, 16) + dt.timedelta(days=offset)

        def add(kind, name, hour, minutes, day=day):
            start = dt.datetime.combine(day, dt.time(hour, 0), tzinfo=ZONE)
            end = start + dt.timedelta(minutes=minutes)
            passes.append({"name": f"{day}-{name}", "kind": kind, "start": start.isoformat(), "end": end.isoformat()})

        add("morning", "morning", 8, 10)
        for index in range(shorts):
            add("short", f"short-{index + 1}", 11 + 2 * index, 20)
        add("evening", "evening", 18, 75)
    path = tmp_path / "plan.json"
    path.write_text(json.dumps({"pass_plan": 1, "timezone": "America/Los_Angeles", "passes": passes}))
    return path


def _epoch(day, hour, minute=0, second=0):
    return int(dt.datetime(2026, 12, day, hour, minute, second, tzinfo=ZONE).timestamp())


def _morning(tmp_path, plan, day, days=3):
    state_path = tmp_path / "state.json"
    source, writes, state, _gone = opsplan.plan_morning(
        plan, state_path, dt.date(2026, 12, day), days, NINE, TIMING
    )
    opsplan.store_state(state_path, state)
    return source, writes, state


def test_each_pass_gets_a_start_and_an_end_row_inside_the_pass(tmp_path):
    _, writes, _ = _morning(tmp_path, _plan(tmp_path), 16, days=1)
    rows = {item.name: (index, item) for index, item in writes}
    # The start row of the morning pass in progress is past and is not written
    assert "2026-12-16-morning-start" not in rows
    assert rows["2026-12-16-morning-end"][1].due == _epoch(16, 8, 10) - 15
    assert rows["2026-12-16-short-1-start"][1].due == _epoch(16, 11) + 5
    assert rows["2026-12-16-short-1-start"][1].file == "pass_start.wasm"
    assert rows["2026-12-16-short-1-end"][1].file == "pass_end.wasm"
    assert rows["2026-12-16-evening-end"][1].due == _epoch(16, 19, 15) - 15
    assert rows["2026-12-16-collect-0900"][1] == opsplan.Activity(
        "collect", "2026-12-16-collect-0900", _epoch(16, 9), "timelapse.wasm"
    )


def test_the_morning_pass_opens_the_link_without_the_catalog(tmp_path):
    _, writes, _ = _morning(tmp_path, _plan(tmp_path), 16)
    files = {item.name: item.file for _, item in writes}
    assert files["2026-12-17-morning-start"] == "pass_open.wasm"
    assert files["2026-12-17-morning-end"] == "pass_end.wasm"


def test_rows_are_unique_and_the_start_up_row_is_never_written(tmp_path):
    _, writes, _ = _morning(tmp_path, _plan(tmp_path), 16)
    passes = [index for index, item in writes if item.table == "pass"]
    assert len(set(passes)) == len(passes) == 3 * 6 - 1
    assert 0 not in passes and max(passes) < 64
    assert sorted(index for index, item in writes if item.table == "collect") == [0, 1, 2]


def test_a_rerun_of_the_same_morning_writes_the_same_rows(tmp_path):
    plan = _plan(tmp_path)
    first = _morning(tmp_path, plan, 16)
    second = _morning(tmp_path, plan, 16)
    assert first[0] == second[0] and first[2] == second[2]


def test_the_next_morning_keeps_the_rows_it_shares_and_adds_the_new_day(tmp_path):
    plan = _plan(tmp_path)
    first = {item.name: index for index, item in _morning(tmp_path, plan, 16)[1]}
    second = {item.name: index for index, item in _morning(tmp_path, plan, 17)[1]}
    shared = set(first) & set(second)
    assert shared and all(first[name] == second[name] for name in shared)
    new = set(second) - set(first)
    assert new == {
        f"2026-12-19-{name}"
        for name in ("morning-start", "morning-end", "short-1-start", "short-1-end", "evening-start", "evening-end")
    } | {"2026-12-19-collect-0900"}
    assert not {second[name] for name in new} & {second[name] for name in shared}


def test_a_full_table_reuses_the_rows_whose_time_passed_oldest_first(tmp_path, monkeypatch):
    monkeypatch.setitem(opsplan.TABLES, "pass", {"scheduler": "seqScheduler", "rows": 19, "reserved": 1})
    plan = _plan(tmp_path, days=5)
    first = {item.name: index for index, item in _morning(tmp_path, plan, 16)[1]}  # 17 rows, 1 left
    writes = _morning(tmp_path, plan, 17)[1]
    new = [(item.name, index) for index, item in writes if item.table == "pass" and item.name not in first]
    assert new[0] == ("2026-12-19-morning-start", 18)
    # then the rows of the 16th, oldest first
    assert new[1] == ("2026-12-19-morning-end", first["2026-12-16-morning-end"])
    assert new[2] == ("2026-12-19-short-1-start", first["2026-12-16-short-1-start"])
    indexes = [index for index, item in writes if item.table == "pass"]
    assert len(set(indexes)) == len(indexes)


def test_no_row_still_to_come_is_overwritten(tmp_path, monkeypatch):
    monkeypatch.setitem(opsplan.TABLES, "pass", {"scheduler": "seqScheduler", "rows": 10, "reserved": 1})
    with pytest.raises(opsplan.PlanError, match="no free row"):
        _morning(tmp_path, _plan(tmp_path), 16)
    assert not (tmp_path / "state.json").exists()


def test_the_sequence_sets_each_row_then_saves_both_tables(tmp_path):
    source, writes, _ = _morning(tmp_path, _plan(tmp_path), 16)
    body = [line.strip() for line in source.splitlines() if line.strip().startswith("Operational.")]
    assert len(body) == len(writes) + 2
    assert body[-2:] == ["Operational.collectScheduler.SAVE_TABLE();", "Operational.seqScheduler.SAVE_TABLE();"]
    index, _item = next(w for w in writes if w[1].name == "2026-12-16-evening-start")
    assert (
        f"Operational.seqScheduler.SET_ROW({index}, at({_epoch(16, 18) + 5}), TimeMode::ABSOLUTE, "
        '"pass_start.wasm".into(), BusyPolicy::WAIT_FOR_RUNNING);'
    ) in body


def test_a_missed_morning_leaves_the_next_two_days_scheduled(tmp_path):
    plan = _plan(tmp_path)
    _, _, state = _morning(tmp_path, plan, 16)
    names = {row["name"] for row in state["tables"]["pass"].values()}
    assert {"2026-12-17-evening-start", "2026-12-18-morning-start", "2026-12-18-evening-end"} <= names


@pytest.mark.parametrize(
    "document",
    [
        {"passes": []},
        {"pass_plan": 1, "timezone": "America/Los_Angeles"},
        {"pass_plan": 1, "timezone": "Nowhere/None", "passes": []},
        {"pass_plan": 1, "timezone": "UTC", "passes": [{"name": "a", "kind": "noon", "start": "2026-12-16T08:00:00+00:00", "end": "2026-12-16T09:00:00+00:00"}]},
        {"pass_plan": 1, "timezone": "UTC", "passes": [{"name": "a", "kind": "short", "start": "2026-12-16T08:00:00", "end": "2026-12-16T09:00:00"}]},
        {"pass_plan": 1, "timezone": "UTC", "passes": [{"name": "a", "kind": "short", "start": "2026-12-16T09:00:00+00:00", "end": "2026-12-16T08:00:00+00:00"}]},
    ],
)
def test_an_invalid_plan_is_rejected(tmp_path, document):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(document))
    with pytest.raises(opsplan.PlanError):
        opsplan.load_passes(path)


def test_a_pass_shorter_than_its_margins_is_rejected(tmp_path):
    path = tmp_path / "plan.json"
    passes = [{"name": "m", "kind": "morning", "start": "2026-12-16T08:00:00-08:00", "end": "2026-12-16T08:00:15-08:00"}]
    path.write_text(json.dumps({"pass_plan": 1, "timezone": "America/Los_Angeles", "passes": passes}))
    with pytest.raises(opsplan.PlanError, match="shorter"):
        opsplan.plan_morning(path, tmp_path / "s.json", dt.date(2026, 12, 16), 1, [], TIMING, now=0)


def test_an_end_lead_of_zero_is_rejected():
    with pytest.raises(opsplan.PlanError):
        opsplan.Timing(end_lead_s=0)


def test_the_loop_and_an_early_radio_stop_do_not_move_the_rows(tmp_path):
    """Flight is told the planned end only: the radio stop of the emulator is a surprise to it"""
    path = _plan(tmp_path)
    plain = opsplan.activities(*opsplan.load_passes(path), dt.date(2026, 12, 16), 2, [], opsplan.Timing())
    document = yaml.safe_load(path.read_text())
    for item in document["passes"]:
        item["loop"] = "closed"
        if item["kind"] != "morning":
            start = dt.datetime.fromisoformat(item["start"])
            item["radio_end"] = (start + dt.timedelta(minutes=5)).isoformat()
    path.write_text(yaml.safe_dump(document))
    assert opsplan.activities(*opsplan.load_passes(path), dt.date(2026, 12, 16), 2, [], opsplan.Timing()) == plain


def test_a_state_file_of_another_shape_is_rejected(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"version": 1, "tables": {"pass": {"0": {"name": "x", "due": 1, "file": "f"}}, "collect": {}}}))
    with pytest.raises(opsplan.PlanError, match="outside"):
        opsplan.load_state(path)


def test_rows_no_longer_planned_are_disabled_and_freed(tmp_path):
    state_path = tmp_path / "state.json"
    day = dt.date(2026, 12, 16)
    _, _, state, gone = opsplan.plan_morning(_plan(tmp_path, shorts=2), state_path, day, 2, NINE, TIMING)
    assert gone == []
    opsplan.store_state(state_path, state)
    # the plan is written again with one short pass a day, and the collection run moves to 10:00
    source, _writes, state, gone = opsplan.plan_morning(
        _plan(tmp_path, shorts=1), state_path, day, 2, [dt.time(10, 0)], TIMING
    )
    assert sorted(item.name for _, item in gone) == [
        "2026-12-16-collect-0900",
        "2026-12-16-short-2-end",
        "2026-12-16-short-2-start",
        "2026-12-17-collect-0900",
        "2026-12-17-short-2-end",
        "2026-12-17-short-2-start",
    ]
    for index, item in gone:
        scheduler = opsplan.TABLES[item.table]["scheduler"]
        assert f"Operational.{scheduler}.SET_ROW_ENABLED({index}, Dict::Fw::Enabled::DISABLED);" in source
    withdrawn = {
        row["name"] for table in state["tables"].values() for row in table.values() if row.get("withdrawn")
    }
    assert withdrawn == {item.name for _, item in gone}
    # a rerun, or a later sequence when this one never ran, repeats the disables
    opsplan.store_state(state_path, state)
    again, _writes, state, repeated = opsplan.plan_morning(
        _plan(tmp_path, shorts=1), state_path, day, 2, [dt.time(10, 0)], TIMING
    )
    assert again == source and repeated == gone
    # a withdrawn row whose time has passed is no longer disabled
    opsplan.store_state(state_path, state)
    _, _, _, later = opsplan.plan_morning(
        _plan(tmp_path, shorts=1), state_path, dt.date(2026, 12, 17), 1, [dt.time(10, 0)], TIMING
    )
    assert sorted(item.name for _, item in later) == [
        "2026-12-17-collect-0900",
        "2026-12-17-short-2-end",
        "2026-12-17-short-2-start",
    ]


def test_a_row_after_the_days_planned_is_left_alone(tmp_path):
    state_path = tmp_path / "state.json"
    day = dt.date(2026, 12, 16)
    _, _, state, _ = opsplan.plan_morning(_plan(tmp_path, shorts=2), state_path, day, 2, NINE, TIMING)
    opsplan.store_state(state_path, state)
    _, _, _, gone = opsplan.plan_morning(_plan(tmp_path, shorts=1), state_path, day, 1, NINE, TIMING)
    assert sorted(item.name for _, item in gone) == ["2026-12-16-short-2-end", "2026-12-16-short-2-start"]


def test_a_withdrawn_row_is_reused_before_a_row_that_ran(tmp_path):
    state_path = tmp_path / "state.json"
    state = opsplan.empty_state()
    rows = opsplan.TABLES["collect"]["rows"]
    for index in range(rows):
        state["tables"]["collect"][str(index)] = {"name": f"old-{index}", "due": _epoch(15, 9) + index, "file": "f"}
    state["tables"]["collect"]["5"] = {"name": "dropped", "due": _epoch(20, 9), "file": "f", "withdrawn": True}
    opsplan.store_state(state_path, state)
    source, writes, state, gone = opsplan.plan_morning(
        _plan(tmp_path), state_path, dt.date(2026, 12, 16), 1, NINE, TIMING
    )
    assert [index for index, item in writes if item.table == "collect"] == [5]
    assert gone == [] and "DISABLED" not in source
    assert "withdrawn" not in state["tables"]["collect"]["5"]


def test_a_plan_with_no_collection_run_writes_the_passes_only(tmp_path):
    _, writes, _, _ = opsplan.plan_morning(
        _plan(tmp_path), tmp_path / "s.json", dt.date(2026, 12, 16), 1, None, TIMING
    )
    assert {item.table for _, item in writes} == {"pass"}


def test_overlapping_passes_and_unsafe_names_are_refused(tmp_path):
    def write(passes):
        path = tmp_path / "bad.json"
        path.write_text(json.dumps({"pass_plan": 1, "timezone": "America/Los_Angeles", "passes": passes}))
        return path

    one = {"name": "a", "kind": "short", "start": "2026-12-16T10:00:00-08:00", "end": "2026-12-16T10:30:00-08:00"}
    with pytest.raises(opsplan.PlanError, match="starts before"):
        opsplan.load_passes(write([one, {**one, "name": "b", "start": "2026-12-16T10:20:00-08:00"}]))
    with pytest.raises(opsplan.PlanError, match="pass name"):
        opsplan.load_passes(write([{**one, "name": "a\n    panic!();"}]))


def test_collection_runs_are_checked_before_any_row_is_taken(tmp_path):
    plan, day = _plan(tmp_path), dt.date(2026, 12, 16)
    times = [dt.time(hour, 0) for hour in range(9, 18)]
    with pytest.raises(opsplan.PlanError, match="exceed"):
        opsplan.plan_morning(plan, tmp_path / "s.json", day, 2, times, TIMING)
    # the same time given twice is one run
    _, writes, _, _ = opsplan.plan_morning(plan, tmp_path / "s.json", day, 1, NINE + NINE, TIMING)
    assert [item.table for _, item in writes].count("collect") == 1
    with pytest.raises(opsplan.PlanError, match="does not exist"):
        opsplan.activities([], ZONE, dt.date(2026, 3, 8), 1, [dt.time(2, 30)], TIMING)


def test_row_wanted_again_is_no_longer_disabled(tmp_path):
    state_path = tmp_path / "state.json"
    day = dt.date(2026, 12, 16)
    _, _, state, _ = opsplan.plan_morning(_plan(tmp_path, shorts=2), state_path, day, 2, NINE, TIMING)
    opsplan.store_state(state_path, state)
    _, _, state, gone = opsplan.plan_morning(_plan(tmp_path, shorts=1), state_path, day, 2, NINE, TIMING)
    assert gone
    opsplan.store_state(state_path, state)
    _, _, state, gone = opsplan.plan_morning(_plan(tmp_path, shorts=2), state_path, day, 2, NINE, TIMING)
    assert gone == []
    assert not any(row.get("withdrawn") for table in state["tables"].values() for row in table.values())


def test_bursts_run_while_the_catalog_is_sent_and_while_the_link_is_closed(tmp_path):
    passes, zone = opsplan.load_passes(_plan(tmp_path))
    wanted = opsplan.activities(passes, zone, dt.date(2026, 12, 16), 2, [], TIMING, bursts=True)
    bursts = {item.name: item for item in wanted if item.file == "burst.wasm"}
    assert sorted(bursts) == [
        "2026-12-16-evening-burst",
        "2026-12-16-morning-gap-burst",
        "2026-12-17-evening-burst",
        "2026-12-17-morning-gap-burst",
    ]
    assert all(item.table == "pass" for item in bursts.values())
    # in the pass: after the start row, before the end row
    assert bursts["2026-12-16-evening-burst"].due == _epoch(16, 18, 2)
    # between passes: midway from the end of the morning pass (08:10) to the next pass (11:00)
    assert bursts["2026-12-16-morning-gap-burst"].due == _epoch(16, 9, 35)
    # without the option the rows are those of before
    plain = opsplan.activities(passes, zone, dt.date(2026, 12, 16), 2, [], TIMING)
    assert plain == [item for item in wanted if item.file != "burst.wasm"]


def test_three_days_of_the_most_passes_with_bursts_fit_the_table(tmp_path):
    passes, zone = opsplan.load_passes(_plan(tmp_path, shorts=3))
    wanted = opsplan.activities(passes, zone, dt.date(2026, 12, 16), 3, [], TIMING, bursts=True)
    table = opsplan.TABLES["pass"]
    assert len([item for item in wanted if item.table == "pass"]) == 36 <= table["rows"] - table["reserved"]


def test_an_evening_pass_that_ends_before_its_burst_has_none_and_keeps_its_rows(tmp_path):
    passes, zone = opsplan.load_passes(_plan(tmp_path))
    late = opsplan.Timing(burst_delay_s=75 * 60)
    wanted = opsplan.activities(passes, zone, dt.date(2026, 12, 16), 1, [], late, True)
    names = [item.name for item in wanted]
    assert "2026-12-16-evening-burst" not in names
    assert {"2026-12-16-evening-start", "2026-12-16-evening-end", "2026-12-16-morning-gap-burst"} <= set(names)
    with pytest.raises(opsplan.PlanError, match="burst_delay_s"):
        opsplan.Timing(burst_delay_s=5)


def test_a_pass_added_by_hand_stays_when_the_plan_is_extended():
    generated = {"passes": [{"name": "d1-morning", "start": "2026-12-19T08:00:00-08:00"}]}
    before = {
        "passes": [
            {"name": "d1-morning", "start": "2026-12-19T08:00:00-08:00"},
            {"name": "extra", "start": "2026-12-19T15:00:00-08:00"},
            {"name": "old-extra", "start": "2026-12-17T15:00:00-08:00"},
        ]
    }
    assert [item["name"] for item in opsplan.added_passes(before, generated)] == ["extra"]
