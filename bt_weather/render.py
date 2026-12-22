from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from bt_weather.astronomy import moon_for_day
from bt_weather.models import AlertStatus, WeatherAlert, WeatherReport
from bt_weather.storage import WeatherSettings


def celsius(fahrenheit: float | None) -> float | None:
    return None if fahrenheit is None else (fahrenheit - 32) * 5 / 9


def temperature(value: float | None, unit: str) -> str:
    if value is None:
        return "unknown"
    converted = celsius(value) if unit == "C" else value
    scale = "Celsius" if unit == "C" else "Fahrenheit"
    return f"{round(converted):.0f} degrees {scale}"


def wind(value: float | None, direction_degrees: float | None, unit: str) -> str:
    if value is None:
        return "wind unavailable"
    factor = {
        "mph": 1.0,
        "km/h": 1.609344,
        "kts": 0.868976,
        "m/s": 0.44704,
    }.get(unit, 1.0)
    direction = wind_direction(direction_degrees)
    unit_words = {
        "mph": "miles per hour",
        "km/h": "kilometers per hour",
        "kts": "knots",
        "m/s": "meters per second",
    }[unit if unit in {"mph", "km/h", "kts", "m/s"} else "mph"]
    leading = f"from the {direction} " if direction else ""
    return f"{leading}at {round(value * factor):.0f} {unit_words}"


def wind_direction(degrees: float | None) -> str:
    if degrees is None:
        return ""
    names = (
        "north",
        "north-northeast",
        "northeast",
        "east-northeast",
        "east",
        "east-southeast",
        "southeast",
        "south-southeast",
        "south",
        "south-southwest",
        "southwest",
        "west-southwest",
        "west",
        "west-northwest",
        "northwest",
        "north-northwest",
    )
    return names[int((degrees % 360) / 22.5 + 0.5) % 16]


def current_report_lines(
    report: WeatherReport,
    settings: WeatherSettings,
) -> list[str]:
    if settings.report_style == "compact":
        return _compact_current_report_lines(report, settings)
    lines = [
        f"Weather for {report.location.label}",
        "",
        *alert_summary_lines(report),
        "",
    ]
    if settings.show_local_time:
        local = local_time_phrase(report.location.timezone)
        if local:
            lines.append(local)
    current = report.current
    if current is None:
        lines.append("No current observation is available.")
    else:
        lead = f"Right now it is {temperature(current.temperature_f, settings.temperature_unit)}"
        if current.condition:
            lead += f" and {current.condition}"
        lines.append(lead + ".")
        if current.feels_like_f is not None and (
            current.temperature_f is None
            or round(current.feels_like_f) != round(current.temperature_f)
        ):
            lines.append(
                f"It feels like {temperature(current.feels_like_f, settings.temperature_unit)}."
            )
        if current.humidity_percent is not None:
            lines.append(f"Humidity is {round(current.humidity_percent):.0f} percent.")
        lines.append(
            "Wind is "
            + wind(
                current.wind_speed_mph,
                current.wind_direction_degrees,
                settings.wind_unit,
            )
            + "."
        )
        if current.wind_gust_mph is not None:
            gust = wind(current.wind_gust_mph, None, settings.wind_unit)
            gust = gust.removeprefix("at ")
            lines.append(f"Gusts reach {gust}.")
        if current.cloud_cover_percent is not None:
            lines.append(f"Cloud cover is {round(current.cloud_cover_percent):.0f} percent.")
        if current.pressure_inhg is not None:
            lines.append(f"Barometric pressure is {current.pressure_inhg:.2f} inches of mercury.")
    if (
        settings.show_air_quality
        and report.air_quality is not None
        and report.air_quality.us_aqi is not None
    ):
        air = report.air_quality
        lines.append(
            f"Air quality index {air.us_aqi}"
            + (f", {air.category.lower()}" if air.category else "")
            + "."
        )
    if report.daily:
        today = report.daily[0]
        if settings.show_uv_index and today.uv_index is not None:
            lines.append(uv_phrase(today.uv_index))
        if settings.show_sun_times and (today.sunrise or today.sunset):
            lines.append(
                "Sunrise "
                f"{friendly_time(today.sunrise) if today.sunrise else 'unavailable'}; "
                "sunset "
                f"{friendly_time(today.sunset) if today.sunset else 'unavailable'}."
            )
        if settings.show_moon:
            lines.append(moon_phrase(today.date))
    lines.append("")
    lines.extend(daily_lines(report, settings))
    lines.append("")
    lines.extend(source_lines(report))
    return lines


def alert_summary_lines(
    report: WeatherReport,
    *,
    compact: bool = False,
) -> list[str]:
    evidence = report.alert_evidence
    if evidence.status == AlertStatus.UNSUPPORTED:
        return [
            "Alert status: unsupported"
            if compact
            else "Weather alerts are not supported for this location by the configured source."
        ]
    if evidence.status == AlertStatus.UNAVAILABLE:
        return [
            "Alert status: unavailable" if compact else "Weather alerts could not be checked.",
            evidence.note or ("Alert source did not respond." if not compact else "Source did not respond."),
        ]
    if evidence.status == AlertStatus.STALE:
        return [
            "Alert status: stale" if compact else "Weather alerts are from a stale result.",
            evidence.note or "The alert source could not be refreshed.",
            *[
                f"{alert.event}: {alert.headline}"
                for alert in report.alerts
            ],
        ]
    if not report.alerts:
        return ["Active alerts: none" if compact else "No active weather alerts."]
    return [
        (
            f"Active alerts: {len(report.alerts)}"
            if compact
            else f"{len(report.alerts)} active weather alert{'s' if len(report.alerts) != 1 else ''}."
        ),
        *[
            f"{alert.event}: {alert.headline}"
            for alert in report.alerts
        ],
    ]


def daily_lines(report: WeatherReport, settings: WeatherSettings) -> list[str]:
    days = report.daily[: settings.daily_days]
    if not days:
        return ["The daily forecast is not available."]
    lines = ["Forecast"]
    for day in days:
        high = temperature(day.high_f, settings.temperature_unit)
        low = temperature(day.low_f, settings.temperature_unit)
        if settings.report_style == "compact":
            lines.extend(
                [
                    day.date,
                    f"Condition: {day.condition or 'unavailable'}",
                    f"High: {high}",
                    f"Low: {low}",
                ]
            )
            if day.precipitation_percent is not None:
                lines.append(
                    f"Precipitation chance: {round(day.precipitation_percent):.0f} percent"
                )
            if settings.show_uv_index and day.uv_index is not None:
                lines.append(f"UV index: {day.uv_index:g}")
            if settings.show_sun_times and (day.sunrise or day.sunset):
                lines.extend(
                    [
                        f"Sunrise: {friendly_time(day.sunrise) if day.sunrise else 'unavailable'}",
                        f"Sunset: {friendly_time(day.sunset) if day.sunset else 'unavailable'}",
                    ]
                )
            if settings.show_moon:
                moon = moon_phrase(day.date)
                if moon:
                    lines.append(moon.removesuffix("."))
            continue
        details: list[str] = [f"{day.date}: {day.condition}.", f"High {high}, low {low}."]
        if day.precipitation_percent is not None:
            details.append(
                f"Precipitation chance {round(day.precipitation_percent):.0f} percent."
            )
        if settings.show_uv_index and day.uv_index is not None:
            details.append(f"UV index {day.uv_index:g}.")
        if settings.show_sun_times and (day.sunrise or day.sunset):
            details.append(
                "Sunrise "
                f"{friendly_time(day.sunrise) if day.sunrise else 'unavailable'}; "
                "sunset "
                f"{friendly_time(day.sunset) if day.sunset else 'unavailable'}."
            )
        if settings.show_moon:
            details.append(moon_phrase(day.date))
        lines.append(" ".join(details))
    return lines


def hourly_lines(report: WeatherReport, settings: WeatherSettings) -> list[str]:
    hours = report.hourly[: settings.hourly_hours]
    if not hours:
        return ["The hourly forecast is not available."]
    lines = ["Hourly forecast"]
    for hour in hours:
        if settings.report_style == "compact":
            lines.extend(
                [
                    friendly_time(hour.starts_at),
                    f"Temperature: {temperature(hour.temperature_f, settings.temperature_unit)}",
                    f"Condition: {hour.condition or 'unavailable'}",
                ]
            )
            if hour.precipitation_percent is not None:
                lines.append(
                    f"Precipitation chance: {round(hour.precipitation_percent):.0f} percent"
                )
            continue
        lines.append(
            f"{friendly_time(hour.starts_at)}: "
            f"{temperature(hour.temperature_f, settings.temperature_unit)}, "
            f"{hour.condition}."
            + (
                f" Precipitation chance {round(hour.precipitation_percent):.0f} percent."
                if hour.precipitation_percent is not None
                else ""
            )
        )
    return lines


def alert_detail_lines(
    alert: WeatherAlert,
    report_style: str = "sentences",
) -> list[str]:
    lines = [
        alert.event,
        alert.headline,
    ]
    if alert.area:
        lines.append(f"Area: {alert.area}")
    if alert.severity or alert.urgency:
        if report_style == "compact":
            lines.extend(
                [
                    f"Severity: {alert.severity or 'unknown'}",
                    f"Urgency: {alert.urgency or 'unknown'}",
                ]
            )
        else:
            lines.append(
                f"Severity: {alert.severity or 'unknown'}. "
                f"Urgency: {alert.urgency or 'unknown'}."
            )
    if alert.description:
        lines.extend(["", "Description", alert.description])
    if alert.instruction:
        lines.extend(["", "Instructions", alert.instruction])
    if alert.sent:
        lines.append(f"Issued: {friendly_time(alert.sent)}")
    if alert.expires:
        lines.append(f"Expires: {friendly_time(alert.expires)}")
    if alert.source:
        lines.append(f"Source: {alert.source}")
    return lines


def _compact_current_report_lines(
    report: WeatherReport,
    settings: WeatherSettings,
) -> list[str]:
    lines = [
        f"Weather: {report.location.label}",
        "",
        *alert_summary_lines(report, compact=True),
        "",
        "Current conditions",
    ]
    if settings.show_local_time:
        local = local_time_phrase(report.location.timezone)
        if local:
            lines.append(local.removesuffix("."))
    current = report.current
    if current is None:
        lines.append("Observation: unavailable")
    else:
        lines.append(
            f"Temperature: {temperature(current.temperature_f, settings.temperature_unit)}"
        )
        if current.condition:
            lines.append(f"Condition: {current.condition}")
        if current.feels_like_f is not None and (
            current.temperature_f is None
            or round(current.feels_like_f) != round(current.temperature_f)
        ):
            lines.append(
                f"Feels like: {temperature(current.feels_like_f, settings.temperature_unit)}"
            )
        if current.humidity_percent is not None:
            lines.append(f"Humidity: {round(current.humidity_percent):.0f} percent")
        lines.append(
            "Wind: "
            + wind(
                current.wind_speed_mph,
                current.wind_direction_degrees,
                settings.wind_unit,
            )
        )
        if current.wind_gust_mph is not None:
            gust = wind(current.wind_gust_mph, None, settings.wind_unit).removeprefix("at ")
            lines.append(f"Gust: {gust}")
        if current.cloud_cover_percent is not None:
            lines.append(f"Cloud cover: {round(current.cloud_cover_percent):.0f} percent")
        if current.pressure_inhg is not None:
            lines.append(f"Pressure: {current.pressure_inhg:.2f} inches of mercury")
    if settings.show_air_quality and report.air_quality is not None:
        air = report.air_quality
        if air.us_aqi is not None:
            value = str(air.us_aqi)
            if air.category:
                value += f", {air.category.lower()}"
            lines.append(f"Air quality index: {value}")
        if air.pm2_5 is not None:
            lines.append(f"PM2.5: {air.pm2_5:g} micrograms per cubic metre")
    if report.daily:
        today = report.daily[0]
        if settings.show_uv_index and today.uv_index is not None:
            lines.append(f"UV index: {round(today.uv_index)}")
        if settings.show_sun_times and (today.sunrise or today.sunset):
            lines.append(
                f"Sunrise: {friendly_time(today.sunrise) if today.sunrise else 'unavailable'}"
            )
            lines.append(
                f"Sunset: {friendly_time(today.sunset) if today.sunset else 'unavailable'}"
            )
        if settings.show_moon:
            moon = moon_phrase(today.date)
            if moon:
                lines.append(moon.removesuffix("."))
    lines.extend(["", *daily_lines(report, settings), "", *source_lines(report)])
    return lines


def alert_menu_label(alert: WeatherAlert) -> str:
    area = f", {alert.area}" if alert.area else ""
    severity = f" [{alert.severity}]" if alert.severity else ""
    return f"{alert.event}{area}{severity}"


def source_lines(report: WeatherReport) -> list[str]:
    report_evidence = report.report_evidence
    lines = [
        f"Weather source: {report_evidence.name or 'unknown'}",
        f"Weather result: {report_evidence.status.value}",
    ]
    alert_evidence = report.alert_evidence
    lines.append(
        f"Alert source: {alert_evidence.source or 'none configured'}; "
        f"result: {alert_evidence.status.value}"
    )
    if report_evidence.checked_at:
        lines.append(f"Checked: {friendly_time(report_evidence.checked_at)}")
    if report_evidence.note:
        lines.append(report_evidence.note)
    if alert_evidence.note and alert_evidence.note != report_evidence.note:
        lines.append(alert_evidence.note)
    lines.extend(report.warnings)
    return lines


def friendly_time(value: str) -> str:
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value
    if moment.tzinfo is None:
        return moment.strftime("%B %d at %I:%M %p")
    return moment.astimezone().strftime("%B %d at %I:%M %p")


def uv_phrase(index: float) -> str:
    value = round(index)
    if value <= 2:
        category = "low"
    elif value <= 5:
        category = "moderate"
    elif value <= 7:
        category = "high"
    elif value <= 10:
        category = "very high"
    else:
        category = "extreme"
    return f"The ultraviolet index is {value}, which is {category}."


def moon_phrase(iso: str) -> str:
    try:
        day = date.fromisoformat(iso)
    except ValueError:
        return ""
    moon = moon_for_day(day)
    return (
        f"Moon: {moon.phase.lower()}, {moon.illumination_percent} percent illuminated."
    )


def local_time_phrase(timezone: str) -> str:
    if not timezone:
        return ""
    try:
        moment = datetime.now(UTC).astimezone(ZoneInfo(timezone))
    except (KeyError, ValueError):
        return ""
    return moment.strftime("Local time there: %A, %B %d at %I:%M %p.")
