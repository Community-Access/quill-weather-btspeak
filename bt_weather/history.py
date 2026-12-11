from __future__ import annotations

import json
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from bt_weather import date_query
from bt_weather.date_query import DateQueryError
from bt_weather.http import HttpError, get_json, query_url
from bt_weather.models import WeatherLocation
from bt_weather.storage import write_json_atomic
from bt_weather.weather_codes import describe

RECENT_DAYS = 92
MAX_YEARS = 85
DEFAULT_YEARS = 20
SETTLING_DAYS = 7
SETTLING_TTL_SECONDS = 6 * 60 * 60
MAX_DAYS = 12_000
WORKERS = 5

DAILY_FIELDS = (
    "weather_code,temperature_2m_max,temperature_2m_min,"
    "apparent_temperature_max,apparent_temperature_min,"
    "precipitation_sum,snowfall_sum,precipitation_hours,"
    "wind_speed_10m_max,wind_gusts_10m_max,"
    "wind_direction_10m_dominant,sunrise,sunset,daylight_duration"
)
HOURLY_FIELDS = (
    "temperature_2m,apparent_temperature,precipitation,snowfall,"
    "weather_code,wind_speed_10m,wind_direction_10m,relative_humidity_2m"
)


@dataclass(slots=True)
class HistoryHour:
    time: str
    temperature_c: float | None = None
    feels_like_c: float | None = None
    precipitation_mm: float | None = None
    snowfall_cm: float | None = None
    code: int | None = None
    wind_kmh: float | None = None
    wind_from: float | None = None
    humidity: float | None = None

    @property
    def condition(self) -> str:
        return describe(self.code)


@dataclass(slots=True)
class HistoryDay:
    date: str
    source: str
    code: int | None = None
    high_c: float | None = None
    low_c: float | None = None
    feels_high_c: float | None = None
    feels_low_c: float | None = None
    precipitation_mm: float | None = None
    snowfall_cm: float | None = None
    precipitation_hours: float | None = None
    wind_max_kmh: float | None = None
    gust_max_kmh: float | None = None
    wind_from: float | None = None
    sunrise: str = ""
    sunset: str = ""
    daylight_seconds: float | None = None
    hours: list[HistoryHour] = field(default_factory=list)

    @property
    def condition(self) -> str:
        return describe(self.code)

    @property
    def has_data(self) -> bool:
        return (
            self.high_c is not None
            or self.low_c is not None
            or self.precipitation_mm is not None
            or bool(self.hours)
        )


@dataclass(slots=True)
class HistoryResult:
    place: str
    days: list[HistoryDay] = field(default_factory=list)
    failed_dates: list[str] = field(default_factory=list)
    note: str = ""
    sources: set[str] = field(default_factory=set)
    requests: int = 0


class HistoryCache:
    def __init__(self, data_dir: Path, location: WeatherLocation) -> None:
        key = f"{location.latitude:.2f},{location.longitude:.2f}"
        safe = key.replace(",", "_").replace(".", "_")
        self.path = data_dir / "weather_history" / f"{safe}.json"
        self.records: dict[str, tuple[HistoryDay, float]] = {}
        self.dirty = False
        self._load()

    def get_day(self, day: date, *, today: date, now: float) -> HistoryDay | None:
        item = self.records.get(day.isoformat())
        if item is None:
            return None
        record, fetched = item
        if day >= today - timedelta(days=SETTLING_DAYS) and (
            day == today or now - fetched >= SETTLING_TTL_SECONDS
        ):
            return None
        return record

    def put_day(self, record: HistoryDay, now: float) -> None:
        self.records[record.date] = (record, now)
        self.dirty = True

    def save(self) -> None:
        if not self.dirty:
            return
        newest = sorted(self.records.values(), key=lambda item: item[1])[-MAX_DAYS:]
        write_json_atomic(
            self.path,
            {
                "version": 1,
                "days": [
                    {"record": asdict(record), "fetched": fetched}
                    for record, fetched in newest
                ],
            },
        )
        self.dirty = False

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, dict) or raw.get("version") != 1:
            return
        for item in raw.get("days", []):
            if not isinstance(item, dict) or not isinstance(item.get("fetched"), (int, float)):
                continue
            record = history_day_from_dict(item.get("record"))
            if record is not None:
                self.records[record.date] = (record, float(item["fetched"]))


class HistoryProvider:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir

    def past_day(
        self,
        location: WeatherLocation,
        day: date,
        *,
        today: date | None = None,
    ) -> HistoryDay:
        today = today or date.today()
        date_query.check(day, today=today)
        cache = HistoryCache(self.data_dir, location)
        now = time.time()
        found = cache.get_day(day, today=today, now=now)
        if found is not None and found.hours:
            return found
        source = "recent" if day > today - timedelta(days=date_query.ARCHIVE_LAG_DAYS) else "archive"
        url = past_day_url(location, day, today)
        found = parse_past_day(get_json(url), day.isoformat(), source)
        if found is None or not found.has_data:
            raise HttpError("Open-Meteo returned no data for that date.", temporary=False)
        cache.put_day(found, now)
        cache.save()
        return found

    def same_date(
        self,
        location: WeatherLocation,
        month: int,
        day: int,
        years: int,
        *,
        today: date | None = None,
    ) -> HistoryResult:
        today = today or date.today()
        wanted = same_date_days(month, day, years, today)
        return self.fetch_days(location, wanted, today=today)

    def date_range(
        self,
        location: WeatherLocation,
        start: date,
        end: date,
        *,
        today: date | None = None,
    ) -> HistoryResult:
        today = today or date.today()
        clipped = date_query.clip_range(date_query.DateQuery(start, end), today=today)
        wanted = [clipped.start + timedelta(days=index) for index in range((clipped.end - clipped.start).days + 1)]
        result = self.fetch_days(location, wanted, today=today)
        result.note = (
            f"Range from {clipped.start.isoformat()} to {clipped.end.isoformat()}."
            if clipped != date_query.DateQuery(start, end)
            else ""
        )
        return result

    def fetch_days(
        self,
        location: WeatherLocation,
        wanted: list[date],
        *,
        today: date,
    ) -> HistoryResult:
        cache = HistoryCache(self.data_dir, location)
        now = time.time()
        result = HistoryResult(place=location.label)
        found: dict[str, HistoryDay] = {}
        missing: list[date] = []
        for day in wanted:
            if day < date_query.EARLIEST or day > today:
                result.failed_dates.append(day.isoformat())
                continue
            cached = cache.get_day(day, today=today, now=now)
            if cached is not None:
                found[cached.date] = cached
                result.sources.add(cached.source)
            else:
                missing.append(day)

        jobs: list[tuple[date, date, str, list[date]]] = []
        recent = [day for day in missing if day > today - timedelta(days=date_query.ARCHIVE_LAG_DAYS)]
        archive = [day for day in missing if day not in recent]
        if recent:
            past = (today - min(recent)).days
            jobs.append((
                min(recent),
                max(recent),
                recent_url(location, past),
                recent,
            ))
        for first, last in _runs(archive):
            while first <= last:
                stop = min(last, first + timedelta(days=13))
                jobs.append((
                    first,
                    stop,
                    archive_url(location, first, stop),
                    [first + timedelta(days=index) for index in range((stop - first).days + 1)],
                ))
                first = stop + timedelta(days=1)

        def fetch(job: tuple[date, date, str, list[date]]) -> tuple[Any, BaseException | None]:
            try:
                return get_json(job[2]), None
            except HttpError as error:
                return None, error

        if jobs:
            with ThreadPoolExecutor(max_workers=min(WORKERS, len(jobs))) as pool:
                outcomes = list(pool.map(fetch, jobs))
            for (first, _last, _url, expected), (raw, error) in zip(jobs, outcomes, strict=False):
                result.requests += 1
                if error is not None:
                    result.failed_dates.extend(day.isoformat() for day in expected)
                    continue
                source = "recent" if first > today - timedelta(days=date_query.ARCHIVE_LAG_DAYS) else "archive"
                expected_set = {day.isoformat() for day in expected}
                for record in parse_daily(raw, source):
                    if record.date not in expected_set or not record.has_data:
                        continue
                    cache.put_day(record, now)
                    found[record.date] = record
                    result.sources.add(source)
        cache.save()
        result.days = sorted(found.values(), key=lambda item: item.date, reverse=True)
        return result


def same_date_days(month: int, day: int, years: int, today: date) -> list[date]:
    count = max(1, min(MAX_YEARS, years))
    result: list[date] = []
    year = today.year
    while len(result) < count and year >= date_query.EARLIEST.year:
        try:
            candidate = date(year, month, day)
        except ValueError:
            year -= 1
            continue
        if candidate <= today:
            result.append(candidate)
        year -= 1
    if not result:
        raise DateQueryError(f"No valid years were found for {month}/{day}.")
    return result


def past_day_url(location: WeatherLocation, day: date, today: date) -> str:
    base = (
        "https://api.open-meteo.com/v1/forecast"
        if day > today - timedelta(days=date_query.ARCHIVE_LAG_DAYS)
        else "https://archive-api.open-meteo.com/v1/archive"
    )
    values: dict[str, Any] = {
        "latitude": f"{location.latitude:.4f}",
        "longitude": f"{location.longitude:.4f}",
        "timezone": "auto",
        "daily": DAILY_FIELDS,
        "hourly": HOURLY_FIELDS,
        "start_date": day.isoformat(),
        "end_date": day.isoformat(),
    }
    return query_url(base, values)


def recent_url(location: WeatherLocation, past_days: int) -> str:
    return query_url(
        "https://api.open-meteo.com/v1/forecast",
        {
            "latitude": f"{location.latitude:.4f}",
            "longitude": f"{location.longitude:.4f}",
            "timezone": "auto",
            "past_days": max(1, min(RECENT_DAYS, past_days)),
            "forecast_days": 1,
            "daily": DAILY_FIELDS,
        },
    )


def archive_url(location: WeatherLocation, start: date, end: date) -> str:
    return query_url(
        "https://archive-api.open-meteo.com/v1/archive",
        {
            "latitude": f"{location.latitude:.4f}",
            "longitude": f"{location.longitude:.4f}",
            "timezone": "auto",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": DAILY_FIELDS,
        },
    )


def parse_past_day(raw: Any, iso: str, source: str) -> HistoryDay | None:
    records = {record.date: record for record in parse_daily(raw, source)}
    day = records.get(iso)
    if day is None:
        return None
    hourly = raw.get("hourly") if isinstance(raw, dict) else None
    if isinstance(hourly, dict):
        times = hourly.get("time") if isinstance(hourly.get("time"), list) else []
        for index, stamp in enumerate(times):
            if not isinstance(stamp, str) or not stamp.startswith(iso):
                continue
            code = _list_number(hourly.get("weather_code"), index)
            day.hours.append(
                HistoryHour(
                    time=stamp,
                    temperature_c=_list_number(hourly.get("temperature_2m"), index),
                    feels_like_c=_list_number(hourly.get("apparent_temperature"), index),
                    precipitation_mm=_list_number(hourly.get("precipitation"), index),
                    snowfall_cm=_list_number(hourly.get("snowfall"), index),
                    code=round(code) if code is not None else None,
                    wind_kmh=_list_number(hourly.get("wind_speed_10m"), index),
                    wind_from=_list_number(hourly.get("wind_direction_10m"), index),
                    humidity=_list_number(hourly.get("relative_humidity_2m"), index),
                )
            )
    return day


def parse_daily(raw: Any, source: str) -> list[HistoryDay]:
    daily = raw.get("daily") if isinstance(raw, dict) else None
    if not isinstance(daily, dict):
        return []
    dates = daily.get("time") if isinstance(daily.get("time"), list) else []
    result: list[HistoryDay] = []
    for index, iso in enumerate(dates):
        if not isinstance(iso, str):
            continue
        code = _list_number(daily.get("weather_code"), index)
        result.append(
            HistoryDay(
                date=iso,
                source=source,
                code=round(code) if code is not None else None,
                high_c=_list_number(daily.get("temperature_2m_max"), index),
                low_c=_list_number(daily.get("temperature_2m_min"), index),
                feels_high_c=_list_number(daily.get("apparent_temperature_max"), index),
                feels_low_c=_list_number(daily.get("apparent_temperature_min"), index),
                precipitation_mm=_list_number(daily.get("precipitation_sum"), index),
                snowfall_cm=_list_number(daily.get("snowfall_sum"), index),
                precipitation_hours=_list_number(daily.get("precipitation_hours"), index),
                wind_max_kmh=_list_number(daily.get("wind_speed_10m_max"), index),
                gust_max_kmh=_list_number(daily.get("wind_gusts_10m_max"), index),
                wind_from=_list_number(daily.get("wind_direction_10m_dominant"), index),
                sunrise=_list_text(daily.get("sunrise"), index),
                sunset=_list_text(daily.get("sunset"), index),
                daylight_seconds=_list_number(daily.get("daylight_duration"), index),
            )
        )
    return result


def history_day_from_dict(raw: object) -> HistoryDay | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("date"), str):
        return None
    try:
        hours = [
            HistoryHour(**hour)
            for hour in raw.get("hours", [])
            if isinstance(hour, dict)
        ]
        values = {key: value for key, value in raw.items() if key != "hours"}
        return HistoryDay(**values, hours=hours)
    except TypeError:
        return None


def _runs(days: Iterable[date]) -> list[tuple[date, date]]:
    ordered = sorted(set(days))
    result: list[tuple[date, date]] = []
    for day in ordered:
        if result and (day - result[-1][1]).days == 1:
            result[-1] = (result[-1][0], day)
        else:
            result.append((day, day))
    return result


def _list_number(values: object, index: int) -> float | None:
    if isinstance(values, list) and index < len(values):
        value = values[index]
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    return None


def _list_text(values: object, index: int) -> str:
    if isinstance(values, list) and index < len(values) and isinstance(values[index], str):
        return values[index]
    return ""
