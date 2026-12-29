"""Choosing a representative NWS station and naming it.

Ported from Quill Weather 3.2.4 (logic and wording only). The NWS stations
list is ordered from the forecast grid point, not from the requested place, so
on a mountain its first entry can be a valley airport. Up to four nearby
stations are weighed by distance and by how much higher or lower each sits
than the place, and the best one with a reading from the last hour is used.
Readings from two stations are never mixed.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TypeVar

FRESH_SECONDS = 3600
MAX_STATIONS = 4
# A height difference can matter greatly in the mountains. Its penalty is
# bounded to 30 km so a distant station does not win solely on altitude.
_ELEVATION_KM_PER_METRE = 0.025
_MAX_ELEVATION_PENALTY_KM = 30.0
_UNKNOWN_HEIGHT_PENALTY_KM = 10.0
_STATION_ID = re.compile(r"[A-Za-z0-9_-]{1,32}")

Reading = TypeVar("Reading")


def finite_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def terrain_elevation(value: object) -> float | None:
    """Plausible metres above mean sea level; do not assume absent units."""
    number = finite_number(value)
    return number if number is not None and -500 <= number <= 9000 else None


def station_elevation(value: object) -> float | None:
    if not isinstance(value, dict):
        return None
    number = finite_number(value.get("value"))
    unit = str(value.get("unitCode", "")).rsplit(":", 1)[-1]
    if number is None:
        return None
    if unit in ("ft", "[ft_i]"):
        number *= 0.3048
    elif unit != "m":
        return None
    return terrain_elevation(number)


def observation_age(observed_at: str, now: datetime) -> float | None:
    """Seconds old only for a valid, timezone-aware, non-future observation."""
    try:
        taken = datetime.fromisoformat(observed_at)
    except (AttributeError, ValueError):
        return None
    if taken.tzinfo is None:
        return None
    seconds = (now - taken).total_seconds()
    return seconds if seconds >= 0 else None


@dataclass(frozen=True, slots=True)
class Station:
    identifier: str
    name: str
    distance_km: float | None
    elevation_m: float | None


def stations_from_json(data: object, latitude: float, longitude: float) -> list[Station]:
    from bt_weather.extras import distance_km

    features = data.get("features") if isinstance(data, dict) else None
    if not isinstance(features, list):
        return []
    stations: list[Station] = []
    seen: set[str] = set()
    for feature in features:
        props = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(props, dict):
            continue
        identifier = props.get("stationIdentifier")
        if not isinstance(identifier, str) or not _STATION_ID.fullmatch(identifier):
            continue
        if identifier in seen:
            continue
        seen.add(identifier)
        geometry = feature.get("geometry")
        coords = (
            geometry.get("coordinates")
            if isinstance(geometry, dict) and geometry.get("type") == "Point"
            else None
        )
        distance = None
        if isinstance(coords, list) and len(coords) >= 2:
            lon, lat = finite_number(coords[0]), finite_number(coords[1])
            if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
                distance = distance_km(latitude, longitude, lat, lon)
        name = props.get("name")
        stations.append(
            Station(
                identifier,
                name.strip() if isinstance(name, str) else "",
                distance,
                station_elevation(props.get("elevation")),
            )
        )
    return stations


def relevance(station: Station, elevation_m: float | None) -> tuple[bool, float]:
    if station.distance_km is None:
        # Unknown distance never masquerades as zero. Ties keep the NWS order.
        return True, 0.0
    penalty = 0.0
    if elevation_m is not None:
        penalty = (
            _UNKNOWN_HEIGHT_PENALTY_KM
            if station.elevation_m is None
            else min(
                _MAX_ELEVATION_PENALTY_KM,
                abs(station.elevation_m - elevation_m) * _ELEVATION_KM_PER_METRE,
            )
        )
    return False, station.distance_km + penalty


def select_reading(
    stations: list[Station],
    elevation_m: float | None,
    read: Callable[[Station], Reading | None],
    *,
    observed_at: Callable[[Reading], str],
    has_temperature: Callable[[Reading], bool],
    now: datetime | None = None,
) -> Reading | None:
    """Try the best fit first, then at most three alternatives.

    ``read`` returns a usable reading from one station, or None. A fresh
    temperature from the most relevant station needs just one request. Missing,
    old or partial readings fall back to the freshest usable one; readings from
    separate stations are never combined.
    """
    ordered = sorted(stations, key=lambda station: relevance(station, elevation_m))[:MAX_STATIONS]
    if not ordered:
        return None
    moment = now or datetime.now(UTC)

    def fresh(reading: Reading) -> bool:
        age = observation_age(observed_at(reading), moment)
        return age is not None and age < FRESH_SECONDS

    first = read(ordered[0])
    if first is not None and fresh(first) and has_temperature(first):
        return first
    readings = [first] if first is not None else []
    readings.extend(reading for station in ordered[1:] if (reading := read(station)) is not None)
    if not readings:
        return None

    # Within a freshness class keep the relevance order for fresh readings;
    # with no fresh reading, prefer the newest known timestamp.
    def rank(reading: Reading) -> tuple[int, bool, float]:
        age = observation_age(observed_at(reading), moment)
        if age is not None and age < FRESH_SECONDS:
            return 0, not has_temperature(reading), 0.0
        return (1, False, age) if age is not None else (2, not has_temperature(reading), 0.0)

    return min(readings, key=rank)


def observation_source_line(
    *,
    station_id: str,
    station_name: str,
    observed_at: str,
    distance_km: float | None,
    station_elevation_m: float | None,
    location_elevation_m: float | None,
    metric: bool,
    observed_when: str = "",
    now: datetime | None = None,
) -> str:
    """Name the measurement site, not the requested place; qualify old or
    unverified observation times. No invented distance."""
    where = f"{station_name} ({station_id})" if station_name else f"station {station_id}"
    tail = f", {observed_when}" if observed_when else ""
    bits = [f"Observed at {where}{tail} (National Weather Service)."]
    if distance_km is not None:
        distance = distance_km if metric else distance_km / 1.609344
        unit = "kilometers" if metric else "miles"
        if distance < 0.1:
            bits.append(f"Less than 0.1 {unit} from the selected location.")
        else:
            bits.append(f"About {distance:.1f} {unit} from the selected location.")
    if station_elevation_m is not None:
        factor = 1.0 if metric else 3.280839895
        unit = "meters" if metric else "feet"
        bits.append(f"Station elevation {round(station_elevation_m * factor):,} {unit}.")
        if location_elevation_m is not None:
            difference = (station_elevation_m - location_elevation_m) * factor
            height = round(abs(difference))
            if height < 10:
                bits.append("Near the selected location's estimated terrain elevation (Open-Meteo).")
            else:
                direction = "higher" if difference > 0 else "lower"
                bits.append(
                    f"About {height:,} {unit} {direction} than the selected location's estimated "
                    "terrain elevation (Open-Meteo)."
                )
    moment = now if now is not None and now.tzinfo is not None else datetime.now(UTC)
    age = observation_age(observed_at, moment)
    if age is None:
        bits.append("The observation time could not be verified.")
    else:
        if not observed_when:
            minutes = round(age / 60)
            bits.append(f"The observation is {minutes} {'minute' if minutes == 1 else 'minutes'} old.")
        if age >= FRESH_SECONDS:
            bits.append("This is an older observation, not a fresh reading.")
    return " ".join(bits)
