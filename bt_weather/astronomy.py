from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime

SYNODIC_MONTH_DAYS = 29.530588853
REFERENCE_NEW_MOON = datetime(2000, 1, 6, 18, 14, tzinfo=UTC)
PHASES = (
    "New Moon",
    "Waxing Crescent",
    "First Quarter",
    "Waxing Gibbous",
    "Full Moon",
    "Waning Gibbous",
    "Last Quarter",
    "Waning Crescent",
)


@dataclass(slots=True)
class Moon:
    phase: str
    illumination_percent: int
    age_days: float


def moon_for_day(day: date) -> Moon:
    moment = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
    days = (moment - REFERENCE_NEW_MOON).total_seconds() / 86_400
    age = days % SYNODIC_MONTH_DAYS
    fraction = age / SYNODIC_MONTH_DAYS
    index = int((fraction * 8) + 0.5) % 8
    illumination = round((1 - math.cos(2 * math.pi * fraction)) * 50)
    return Moon(PHASES[index], illumination, age)
