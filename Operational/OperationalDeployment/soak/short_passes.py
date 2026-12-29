#!/usr/bin/env python3
"""Bench tool: keeps the pass plan of a conducted run filled with frequent short passes.

Blocks of BLOCK_S seconds from an epoch. Each block opens with a patch pass (kind morning: the morning test
writes the scheduler rows), then short data passes with short gaps, some cut early by the radio. The plan
file holds the blocks up to the current one and the patch pass of the next, so one patch never asks for
more rows than the 64-row table has. The context of the run must say "generate": false.

    roller.py <pass-plan.json> <epoch ISO 8601> [--control host:port] [--once]
"""
import argparse, datetime as dt, json, random, sys, time
from pathlib import Path
from zoneinfo import ZoneInfo

SEED = 20261221
BLOCK_S = 4 * 3600
PATCH_S = (420, 480)          # patch pass: its end row must be due more than 120 s after the patch runs
PASS_S = (150, 360)
GAP_S = (240, 420)            # the pass test settles, fetches, and the next starts 30 s before its pass
PATCH_GAP_S = 330             # the morning test starts 240 s before its pass
EVENING_EVERY = 8             # kind evening: a burst of products 120 s into the pass
EVENING_MIN_S = 300
EARLY_STOP_CHANCE, EARLY_STOP_FRACTION = 0.35, (0.3, 0.8)
CLOSED_LOOP_CHANCE = 0.5
MAX_ROWS = 58                 # of 63 usable: start and end per pass, bursts, and the next patch pass
AHEAD_S = 20 * 60             # a block enters the plan this long before it starts


def block(index: int, epoch: dt.datetime, zone) -> list[dict]:
    rng = random.Random(f"{SEED}/{index}")
    start = epoch + dt.timedelta(seconds=index * BLOCK_S)
    limit = start + dt.timedelta(seconds=BLOCK_S - PATCH_GAP_S)

    def item(name, kind, first, seconds, cut):
        last = first + dt.timedelta(seconds=seconds)
        entry = {"name": name, "kind": kind, "start": first.astimezone(zone).isoformat(),
                 "end": last.astimezone(zone).isoformat(),
                 "loop": "closed" if rng.random() < CLOSED_LOOP_CHANCE else "open"}
        early, fraction = rng.random(), rng.uniform(*EARLY_STOP_FRACTION)
        if cut and early < EARLY_STOP_CHANCE:
            entry["radio_end"] = (first + dt.timedelta(seconds=round(seconds * fraction))).astimezone(zone).isoformat()
        return entry, last

    entry, at = item(f"sp-{index:04d}-patch", "morning", start, rng.randint(*PATCH_S), False)
    passes, rows, number = [entry], 3 + 2, 0
    while True:
        number += 1
        first = at + dt.timedelta(seconds=rng.randint(*GAP_S))
        evening = number % EVENING_EVERY == 0
        seconds = rng.randint(*PASS_S)
        if evening:
            seconds = max(seconds, EVENING_MIN_S)
        cost = 3 if evening else 2
        if first + dt.timedelta(seconds=seconds) > limit or rows + cost > MAX_ROWS:
            break
        entry, at = item(f"sp-{index:04d}-{number:02d}", "evening" if evening else "short", first, seconds, True)
        passes.append(entry)
        rows += cost
    return passes


def visible(now: dt.datetime, epoch: dt.datetime, zone) -> list[dict]:
    current = max(0, int(((now - epoch).total_seconds() + AHEAD_S) // BLOCK_S))
    passes = [entry for index in range(current + 1) for entry in block(index, epoch, zone)]
    return passes + block(current + 1, epoch, zone)[:1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("epoch")
    parser.add_argument("--control", default="127.0.0.1:50100")
    parser.add_argument("--once", action="store_true", help="write the plan and end; the emulator is not told")
    args = parser.parse_args()
    epoch = dt.datetime.fromisoformat(args.epoch)
    loaded = None
    while True:
        now = dt.datetime.now(dt.timezone.utc)
        document = json.loads(args.plan.read_text(encoding="utf-8"))
        zone = ZoneInfo(document["timezone"])
        # Passes of the plan before the epoch that already ended stay: they are on record
        kept = [p for p in document["passes"]
                if not p["name"].startswith("sp-") and dt.datetime.fromisoformat(p["end"]) < min(now, epoch)]
        passes = kept + visible(now, epoch, zone)
        if passes != document["passes"]:
            document["passes"] = passes
            temporary = Path(str(args.plan) + ".roll")
            temporary.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
            temporary.replace(args.plan)
            print(f"{now:%Y-%m-%dT%H:%M:%SZ} plan: {len(passes)} passes, last {passes[-1]['name']}", flush=True)
        if args.once:
            return 0
        names = [p["name"] for p in passes]
        if names != loaded:
            try:
                from fprime_link_emulator.cli import send_command
                reply = send_command(args.control, f"schedule load {args.plan.resolve()}")
                loaded = names
                print(f"{now:%Y-%m-%dT%H:%M:%SZ} emulator: {reply}", flush=True)
            except Exception as error:  # the ground may be restarting: tried again in a minute
                print(f"{now:%Y-%m-%dT%H:%M:%SZ} emulator: {error}", flush=True)
        time.sleep(30)


if __name__ == "__main__":
    sys.exit(main())
