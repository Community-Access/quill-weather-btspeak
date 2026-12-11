from __future__ import annotations

from datetime import date
from statistics import mean

from bt_weather.history import HistoryDay, HistoryResult

CREDIT_OPEN_METEO = "Weather data by Open-Meteo.com, under the CC BY 4.0 licence."
CREDIT_ERA5 = (
    "Historical data: Copernicus Climate Change Service ERA5 reanalysis, via Open-Meteo."
)


def past_day_lines(
    day: HistoryDay,
    place: str,
    temperature_unit: str,
    *,
    hour_limit: int = 24,
) -> list[str]:
    lines = [
        f"Weather on {friendly_date(day.date)} in {place}",
        f"Conditions: {day.condition}.",
        f"High {temperature(day.high_c, temperature_unit)}, low {temperature(day.low_c, temperature_unit)}.",
    ]
    if day.feels_high_c is not None or day.feels_low_c is not None:
        lines.append(
            f"Feels-like high {temperature(day.feels_high_c, temperature_unit)}, "
            f"feels-like low {temperature(day.feels_low_c, temperature_unit)}."
        )
    if day.precipitation_mm is not None:
        lines.append(f"Precipitation: {precipitation(day.precipitation_mm, temperature_unit)}.")
    if day.snowfall_cm:
        lines.append(f"Snowfall: {snowfall(day.snowfall_cm, temperature_unit)}.")
    if day.precipitation_hours is not None:
        lines.append(f"Precipitation lasted about {day.precipitation_hours:.1f} hours.")
    if day.wind_max_kmh is not None:
        lines.append(
            f"Maximum wind: {wind(day.wind_max_kmh, temperature_unit)}."
        )
    if day.gust_max_kmh is not None:
        lines.append(
            f"Maximum gust: {wind(day.gust_max_kmh, temperature_unit)}."
        )
    if day.sunrise or day.sunset:
        lines.append(
            "Sunrise "
            f"{friendly_time(day.sunrise) if day.sunrise else 'unavailable'}; "
            "sunset "
            f"{friendly_time(day.sunset) if day.sunset else 'unavailable'}."
        )
    if day.daylight_seconds is not None:
        hours, remainder = divmod(round(day.daylight_seconds / 60), 60)
        lines.append(f"Daylight: {hours} hours and {remainder} minutes.")
    if day.hours:
        lines.extend(["", "Hourly observations"])
        for hour in day.hours[: max(0, hour_limit)]:
            pieces = [
                f"{friendly_time(hour.time)}",
                temperature(hour.temperature_c, temperature_unit),
                hour.condition,
            ]
            if hour.precipitation_mm is not None and hour.precipitation_mm > 0:
                pieces.append(
                    f"{precipitation(hour.precipitation_mm, temperature_unit)} precipitation"
                )
            if hour.wind_kmh is not None:
                pieces.append(f"wind {wind(hour.wind_kmh, temperature_unit)}")
            if hour.humidity is not None:
                pieces.append(f"humidity {round(hour.humidity)} percent")
            lines.append(", ".join(pieces) + ".")
    lines.extend(["", *credits({day.source})])
    return lines


def same_date_lines(
    result: HistoryResult,
    month: int,
    day: int,
    temperature_unit: str,
) -> list[str]:
    chosen = date(2024, month, day)
    name = f"{chosen.strftime('%B')} {chosen.day}"
    lines = [f"{name} weather history for {result.place}."]
    rows = [row for row in result.days if row.has_data]
    if not rows:
        lines.append("Open-Meteo had no data for those years.")
        if result.failed_dates:
            lines.append(f"{len(result.failed_dates)} years could not be fetched.")
        lines.extend(source_lines(result))
        return lines

    highs = [row.high_c for row in rows if row.high_c is not None]
    lows = [row.low_c for row in rows if row.low_c is not None]
    if highs and lows:
        lines.append(
            f"Across {len(rows)} years, the high averaged "
            f"{temperature(mean(highs), temperature_unit)} and the low averaged "
            f"{temperature(mean(lows), temperature_unit)}."
        )
    warm = _extreme(rows, "high_c", highest=True)
    cold = _extreme(rows, "low_c", highest=False)
    wet = _extreme(rows, "precipitation_mm", highest=True)
    facts: list[str] = []
    if warm is not None:
        facts.append(
            f"warmest high {temperature(warm[1], temperature_unit)} in {warm[0].date[:4]}"
        )
    if cold is not None:
        facts.append(
            f"coldest low {temperature(cold[1], temperature_unit)} in {cold[0].date[:4]}"
        )
    if wet is not None and wet[1] > 0:
        facts.append(
            f"wettest {precipitation(wet[1], temperature_unit)} in {wet[0].date[:4]}"
        )
    if facts:
        lines.append("In the years found: " + "; ".join(facts) + ".")
    wet_days = sum(
        1
        for row in rows
        if (row.precipitation_mm or 0) >= 0.2 or (row.snowfall_cm or 0) > 0
    )
    if len(rows) > 1:
        lines.append(
            f"Rain or snow occurred on this date in {wet_days} of {len(rows)} years."
        )
    if result.failed_dates:
        lines.append(
            f"{len(result.failed_dates)} of the requested years could not be fetched."
        )
    lines.extend(["", "Year details"])
    lines.extend(history_row_lines(row, temperature_unit) for row in rows)
    lines.extend(["", *source_lines(result)])
    return lines


def range_lines(
    result: HistoryResult,
    temperature_unit: str,
) -> list[str]:
    rows = sorted([row for row in result.days if row.has_data], key=lambda item: item.date)
    if not rows:
        lines = [f"No historical days were available for {result.place}."]
        if result.failed_dates:
            lines.append(f"{len(result.failed_dates)} days could not be fetched.")
        return [*lines, *source_lines(result)]
    highs = [row.high_c for row in rows if row.high_c is not None]
    lows = [row.low_c for row in rows if row.low_c is not None]
    lines = [
        (
            f"{friendly_date(rows[0].date)} to {friendly_date(rows[-1].date)} in {result.place}. "
            f"{len(rows)} days found."
        )
    ]
    if highs and lows:
        lines.append(
            f"Highs averaged {temperature(mean(highs), temperature_unit)} and lows "
            f"averaged {temperature(mean(lows), temperature_unit)}."
        )
    warm = _extreme(rows, "high_c", highest=True)
    cold = _extreme(rows, "low_c", highest=False)
    wet = _extreme(rows, "precipitation_mm", highest=True)
    if warm is not None:
        lines.append(
            f"Warmest day: {friendly_date(warm[0].date)}, "
            f"{temperature(warm[1], temperature_unit)}."
        )
    if cold is not None:
        lines.append(
            f"Coldest low: {friendly_date(cold[0].date)}, "
            f"{temperature(cold[1], temperature_unit)}."
        )
    total = sum(row.precipitation_mm or 0 for row in rows)
    if total > 0:
        lines.append(f"Total precipitation: {precipitation(total, temperature_unit)}.")
    if wet is not None and wet[1] > 0:
        lines.append(
            f"Wettest day: {friendly_date(wet[0].date)}, "
            f"{precipitation(wet[1], temperature_unit)}."
        )
    if result.failed_dates:
        lines.append(f"{len(result.failed_dates)} days could not be fetched.")
    lines.extend(["", "Day details"])
    lines.extend(history_row_lines(row, temperature_unit) for row in rows)
    lines.extend(["", *source_lines(result)])
    return lines


def history_row_lines(record: HistoryDay, temperature_unit: str) -> str:
    fields = [
        friendly_date(record.date),
        record.condition,
        f"high {temperature(record.high_c, temperature_unit)}",
        f"low {temperature(record.low_c, temperature_unit)}",
    ]
    if record.precipitation_mm is not None:
        fields.append(f"precipitation {precipitation(record.precipitation_mm, temperature_unit)}")
    if record.snowfall_cm:
        fields.append(f"snow {snowfall(record.snowfall_cm, temperature_unit)}")
    return ", ".join(fields) + "."


def source_lines(result: HistoryResult) -> list[str]:
    lines: list[str] = []
    if "archive" in result.sources:
        lines.append(CREDIT_ERA5)
    lines.append(CREDIT_OPEN_METEO)
    if result.note:
        lines.append(result.note)
    if result.requests:
        lines.append(f"New history requests: {result.requests}. Cached days made no request.")
    return lines


def credits(sources: set[str]) -> list[str]:
    return [
        *( [CREDIT_ERA5] if "archive" in sources else []),
        CREDIT_OPEN_METEO,
    ]


def temperature(celsius: float | None, unit: str) -> str:
    if celsius is None:
        return "unavailable"
    value = celsius if unit == "C" else celsius * 9 / 5 + 32
    scale = "Celsius" if unit == "C" else "Fahrenheit"
    return f"{round(value)} degrees {scale}"


def precipitation(mm: float | None, unit: str) -> str:
    if mm is None:
        return "unavailable"
    if mm <= 0:
        return "none"
    if unit == "C":
        if mm < 0.1:
            return "a trace"
        value = f"{mm:.1f}".removesuffix(".0")
        return f"{value} millimetre{'s' if value != '1' else ''}"
    inches = mm / 25.4
    if inches < 0.005:
        return "a trace"
    return f"{inches:.2f} inches"


def snowfall(cm: float | None, unit: str) -> str:
    if cm is None:
        return "unavailable"
    if unit == "C":
        return f"{cm:.1f}".removesuffix(".0") + " centimetres"
    return f"{cm / 2.54:.1f}".removesuffix(".0") + " inches"


def wind(kmh: float, unit: str) -> str:
    if unit == "C":
        return f"{round(kmh)} kilometers per hour"
    return f"{round(kmh / 1.609344)} miles per hour"


def friendly_date(iso: str) -> str:
    try:
        value = date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{value.strftime('%B')} {value.day}, {value.year}"


def friendly_time(iso: str) -> str:
    if len(iso) >= 16 and "T" in iso:
        try:
            hour = int(iso[11:13])
            minute = int(iso[14:16])
        except ValueError:
            return iso
        suffix = "AM" if hour < 12 else "PM"
        hour = hour % 12 or 12
        return f"{hour}:{minute:02d} {suffix}"
    return iso


def _extreme(
    rows: list[HistoryDay],
    attribute: str,
    *,
    highest: bool,
) -> tuple[HistoryDay, float] | None:
    values = [
        (row, getattr(row, attribute))
        for row in rows
        if getattr(row, attribute) is not None
    ]
    if not values:
        return None
    return max(values, key=lambda item: item[1]) if highest else min(
        values,
        key=lambda item: item[1],
    )
