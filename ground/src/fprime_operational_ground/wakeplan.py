"""Plan of a device that is on only around its activities, in days shorter than a calendar day.

Each day of `day_s` seconds from an epoch holds, at offsets drawn from the seed:

    morning pass     uplink of the rows and downlink
    photo activity   no pass: the link stays closed
    pass with photos a data pass with a photo activity inside it
    evening pass     downlink, about `evening_s` after the morning pass

and is dark for the rest. The passes go into a pass plan the link emulator reads; the activities go into a
file of their own (`opsplan.load_activities`), since the pass plan holds passes only. This is a bench plan:
the generator of fprime-link-emulator plans calendar days.
"""

from __future__ import annotations

import datetime as dt
import random
from zoneinfo import ZoneInfo

DAY_S = 6 * 3600
EVENING_S = 4 * 3600
PHOTOS_S = 15 * 60


def day(index: int, epoch: dt.datetime, zone: ZoneInfo, seed: int, day_s: int = DAY_S) -> tuple[list[dict], list[dict]]:
    """The passes and the activities of day `index`. A day follows from the seed and its index alone."""
    rng = random.Random(f"{seed}/{index}")
    origin = epoch + dt.timedelta(seconds=index * day_s)
    scale = day_s / DAY_S

    def stamp(offset_s: float) -> str:
        return (origin + dt.timedelta(seconds=round(offset_s))).astimezone(zone).isoformat()

    def a_pass(name: str, kind: str, offset_s: float, seconds: int, cut_chance: float) -> dict:
        entry = {
            "name": f"d{index:03d}-{name}",
            "kind": kind,
            "start": stamp(offset_s),
            "end": stamp(offset_s + seconds),
            "loop": rng.choice(("open", "closed")),
        }
        cut, fraction = rng.random(), rng.uniform(0.5, 0.9)
        if cut < cut_chance:
            entry["radio_end"] = stamp(offset_s + seconds * fraction)
        return entry

    def photos(name: str, offset_s: float) -> dict:
        return {"name": f"d{index:03d}-{name}", "start": stamp(offset_s), "end": stamp(offset_s + PHOTOS_S)}

    morning = rng.uniform(0, 300)
    alone = scale * (80 * 60 + rng.uniform(-600, 600))
    both = scale * (160 * 60 + rng.uniform(-600, 600))
    evening = morning + scale * EVENING_S + rng.uniform(-300, 300)
    passes = [
        a_pass("morning", "morning", morning, rng.randint(600, 720), 0.0),
        a_pass("midday", "short", both, 20 * 60, 0.25),
        a_pass("evening", "evening", evening, 30 * 60, 0.25),
    ]
    return passes, [photos("photos", alone), photos("midday-photos", both + 120)]


def generate(epoch: dt.datetime, days: int, seed: int, timezone: str, day_s: int = DAY_S) -> tuple[dict, list[dict]]:
    """The pass plan and the activities of `days` days from `epoch`."""
    if epoch.tzinfo is None:
        raise ValueError("the epoch needs a UTC offset")
    if days < 1 or day_s < 4 * 3600:
        raise ValueError("at least 1 day, of at least 4 hours")
    zone = ZoneInfo(timezone)
    passes, activities = [], []
    for index in range(days):
        some, others = day(index, epoch, zone, seed, day_s)
        passes += some
        activities += others
    return {"pass_plan": 1, "seed": seed, "timezone": timezone, "passes": passes}, activities
