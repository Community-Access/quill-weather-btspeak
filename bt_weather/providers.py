from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Protocol

from bt_weather.alert_sources import canada_url, parse_canadian_alerts
from bt_weather.http import HttpError, get_json, query_url
from bt_weather.models import (
    AirQuality,
    AlertEvidence,
    AlertStatus,
    CurrentConditions,
    DailyPeriod,
    HourlyPeriod,
    LocationResult,
    ReportStatus,
    SourceEvidence,
    WeatherAlert,
    WeatherLocation,
    WeatherReport,
    as_float,
    safe_text,
)
from bt_weather.weather_codes import describe


class WeatherProvider(Protocol):
    def search_locations(self, query: str) -> LocationResult: ...

    def refresh(self, location: WeatherLocation) -> WeatherReport: ...


class OpenMeteoNwsProvider:
    GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
    FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
    NWS_ALERT_URL = "https://api.weather.gov/alerts/active"
    AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

    def search_locations(self, query: str) -> LocationResult:
        text = query.strip()
        if not text:
            return LocationResult(error="Enter a location.")
        try:
            coordinates = _coordinates(text)
        except ValueError as error:
            return LocationResult(error=str(error))
        if coordinates is not None:
            latitude, longitude = coordinates
            return LocationResult(
                locations=[
                    WeatherLocation(
                        identifier=f"coordinates-{latitude:.4f}-{longitude:.4f}",
                        name=f"{latitude:.4f}, {longitude:.4f}",
                        latitude=latitude,
                        longitude=longitude,
                    )
                ]
            )
        candidates = [text]
        if "," in text:
            candidates.append(text.partition(",")[0].strip())
        words = text.split()
        if len(words) > 1:
            candidates.append(words[0])
        seen: set[str] = set()
        try:
            for candidate in candidates:
                if not candidate or candidate.casefold() in seen:
                    continue
                seen.add(candidate.casefold())
                raw = get_json(
                    query_url(
                        self.GEOCODE_URL,
                        {
                            "name": candidate,
                            "count": 8,
                            "language": "en",
                            "format": "json",
                        },
                    )
                )
                locations = parse_locations(raw)
                if locations:
                    return LocationResult(locations=locations)
        except HttpError as error:
            return LocationResult(error=str(error))
        return LocationResult()

    def refresh(self, location: WeatherLocation) -> WeatherReport:
        forecast_raw = get_json(
            query_url(
                self.FORECAST_URL,
                {
                    "latitude": location.latitude,
                    "longitude": location.longitude,
                    "current": (
                        "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,"
                        "precipitation,rain,snowfall,weather_code,cloud_cover,pressure_msl,"
                        "wind_speed_10m,wind_direction_10m,wind_gusts_10m"
                    ),
                    "hourly": "temperature_2m,precipitation_probability,weather_code",
                    "daily": (
                        "weather_code,temperature_2m_max,temperature_2m_min,sunrise,"
                        "sunset,uv_index_max,precipitation_probability_max"
                    ),
                    "temperature_unit": "fahrenheit",
                    "wind_speed_unit": "mph",
                    "precipitation_unit": "inch",
                    "timezone": "auto",
                    "forecast_days": 10,
                    "forecast_hours": 48,
                },
            )
        )
        report = parse_forecast(location, forecast_raw)
        alerts, evidence = self._alerts(location)
        report.alerts = alerts
        report.alert_evidence = evidence
        try:
            air_raw = get_json(
                query_url(
                    self.AIR_QUALITY_URL,
                    {
                        "latitude": location.latitude,
                        "longitude": location.longitude,
                        "current": "us_aqi,pm2_5",
                        "timezone": "auto",
                    },
                )
            )
            report.air_quality = parse_air_quality(air_raw)
        except HttpError as error:
            report.warnings.append(f"Air quality could not be checked: {error}")
        return report

    def _alerts(
        self,
        location: WeatherLocation,
    ) -> tuple[list[WeatherAlert], AlertEvidence]:
        country = location.country_code.upper()
        if country == "CA":
            try:
                raw = get_json(canada_url(location.latitude, location.longitude))
            except HttpError as error:
                return (
                    [],
                    AlertEvidence(
                        source="Environment and Climate Change Canada",
                        status=AlertStatus.UNAVAILABLE,
                        note=str(error),
                    ),
                )
            alerts = parse_canadian_alerts(raw, location.latitude, location.longitude)
            return (
                alerts,
                AlertEvidence(
                    source="Environment and Climate Change Canada",
                    status=AlertStatus.CURRENT,
                    checked_at=utc_now(),
                ),
            )
        if country and country not in {"US", "USA"}:
            return (
                [],
                AlertEvidence(
                    source="National Weather Service",
                    status=AlertStatus.UNSUPPORTED,
                    note="Alerts for this region are not covered by this source.",
                ),
            )
        try:
            raw = get_json(
                query_url(
                    self.NWS_ALERT_URL,
                    {"point": f"{location.latitude:.4f},{location.longitude:.4f}"},
                )
            )
        except HttpError as error:
            if error.status == 404:
                return (
                    [],
                    AlertEvidence(
                        source="National Weather Service",
                        status=AlertStatus.UNSUPPORTED,
                        note="The National Weather Service does not cover this location.",
                    ),
                )
            return (
                [],
                AlertEvidence(
                    source="National Weather Service",
                    status=AlertStatus.UNAVAILABLE,
                    note=str(error),
                ),
            )
        alerts = parse_alerts(raw)
        return (
            alerts,
            AlertEvidence(
                source="National Weather Service",
                status=AlertStatus.CURRENT,
                checked_at=utc_now(),
            ),
        )


def parse_locations(raw: Any) -> list[WeatherLocation]:
    if not isinstance(raw, dict) or not isinstance(raw.get("results"), list):
        return []
    found: list[WeatherLocation] = []
    for index, value in enumerate(raw["results"]):
        if not isinstance(value, dict):
            continue
        latitude = as_float(value.get("latitude"))
        longitude = as_float(value.get("longitude"))
        if latitude is None or longitude is None:
            continue
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            continue
        name = safe_text(value.get("name"))
        admin = safe_text(value.get("admin1"))
        country = safe_text(value.get("country_code"))
        label = ", ".join(part for part in (name, admin, country) if part)
        found.append(
            WeatherLocation(
                identifier=f"search-{index + 1}-{latitude:.4f}-{longitude:.4f}",
                name=label or name or f"{latitude:.4f}, {longitude:.4f}",
                latitude=latitude,
                longitude=longitude,
                country_code=country,
                timezone=safe_text(value.get("timezone")),
            )
        )
    return found


def parse_forecast(location: WeatherLocation, raw: Any) -> WeatherReport:
    if not isinstance(raw, dict):
        raise HttpError("The provider returned an invalid forecast.", temporary=False)

    current_raw = raw.get("current") if isinstance(raw.get("current"), dict) else {}
    current = parse_current(current_raw)
    hourly_raw = raw.get("hourly") if isinstance(raw.get("hourly"), dict) else {}
    daily_raw = raw.get("daily") if isinstance(raw.get("daily"), dict) else {}
    return WeatherReport(
        location=location,
        current=current,
        hourly=parse_hourly(hourly_raw),
        daily=parse_daily(daily_raw),
        report_evidence=SourceEvidence(
            name="Open-Meteo",
            status=ReportStatus.CURRENT,
            checked_at=utc_now(),
        ),
    )


def parse_current(raw: dict[str, Any]) -> CurrentConditions:
    pressure_hpa = as_float(raw.get("pressure_msl"))
    return CurrentConditions(
        temperature_f=as_float(raw.get("temperature_2m")),
        feels_like_f=as_float(raw.get("apparent_temperature")),
        humidity_percent=as_float(raw.get("relative_humidity_2m")),
        cloud_cover_percent=as_float(raw.get("cloud_cover")),
        pressure_inhg=(pressure_hpa / 33.8638866667) if pressure_hpa is not None else None,
        wind_speed_mph=as_float(raw.get("wind_speed_10m")),
        wind_gust_mph=as_float(raw.get("wind_gusts_10m")),
        wind_direction_degrees=as_float(raw.get("wind_direction_10m")),
        condition=describe(raw.get("weather_code")),
        observed_at=safe_text(raw.get("time")),
    )


def parse_hourly(raw: dict[str, Any]) -> list[HourlyPeriod]:
    times = raw.get("time") if isinstance(raw.get("time"), list) else []
    temperatures = raw.get("temperature_2m") if isinstance(raw.get("temperature_2m"), list) else []
    precipitation = (
        raw.get("precipitation_probability")
        if isinstance(raw.get("precipitation_probability"), list)
        else []
    )
    codes = raw.get("weather_code") if isinstance(raw.get("weather_code"), list) else []
    result: list[HourlyPeriod] = []
    for index, stamp in enumerate(times):
        if not isinstance(stamp, str):
            continue
        code = codes[index] if index < len(codes) else None
        result.append(
            HourlyPeriod(
                starts_at=stamp,
                temperature_f=_list_number(temperatures, index),
                precipitation_percent=_list_number(precipitation, index),
                weather_code=code if isinstance(code, int) and not isinstance(code, bool) else None,
                condition=describe(code),
            )
        )
    return result


def parse_daily(raw: dict[str, Any]) -> list[DailyPeriod]:
    dates = raw.get("time") if isinstance(raw.get("time"), list) else []
    highs = raw.get("temperature_2m_max") if isinstance(raw.get("temperature_2m_max"), list) else []
    lows = raw.get("temperature_2m_min") if isinstance(raw.get("temperature_2m_min"), list) else []
    chance = (
        raw.get("precipitation_probability_max")
        if isinstance(raw.get("precipitation_probability_max"), list)
        else []
    )
    codes = raw.get("weather_code") if isinstance(raw.get("weather_code"), list) else []
    sunrise = raw.get("sunrise") if isinstance(raw.get("sunrise"), list) else []
    sunset = raw.get("sunset") if isinstance(raw.get("sunset"), list) else []
    uv = raw.get("uv_index_max") if isinstance(raw.get("uv_index_max"), list) else []
    result: list[DailyPeriod] = []
    for index, date in enumerate(dates):
        if not isinstance(date, str):
            continue
        code = codes[index] if index < len(codes) else None
        result.append(
            DailyPeriod(
                date=date,
                high_f=_list_number(highs, index),
                low_f=_list_number(lows, index),
                precipitation_percent=_list_number(chance, index),
                weather_code=code if isinstance(code, int) and not isinstance(code, bool) else None,
                sunrise=_list_text(sunrise, index),
                sunset=_list_text(sunset, index),
                uv_index=_list_number(uv, index),
                condition=describe(code),
            )
        )
    return result


def parse_alerts(raw: Any) -> list[WeatherAlert]:
    if not isinstance(raw, dict) or not isinstance(raw.get("features"), list):
        raise HttpError("The National Weather Service returned invalid alert data.", temporary=False)
    result: list[WeatherAlert] = []
    for feature in raw["features"]:
        if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
            continue
        properties = feature["properties"]
        identifier = safe_text(feature.get("id")) or safe_text(properties.get("id"))
        event = safe_text(properties.get("event")) or "Weather alert"
        result.append(
            WeatherAlert(
                identifier=identifier,
                event=event,
                severity=safe_text(properties.get("severity")),
                urgency=safe_text(properties.get("urgency")),
                headline=safe_text(properties.get("headline")),
                description=safe_text(properties.get("description")),
                instruction=safe_text(properties.get("instruction")),
                area=safe_text(properties.get("areaDesc")),
                sent=safe_text(properties.get("sent")),
                expires=safe_text(properties.get("expires")),
            )
        )
    return sorted(result, key=lambda alert: alert.priority)


def parse_air_quality(raw: Any) -> AirQuality | None:
    current = raw.get("current") if isinstance(raw, dict) else None
    if not isinstance(current, dict):
        return None
    aqi = as_float(current.get("us_aqi"))
    pm = as_float(current.get("pm2_5"))
    if aqi is None and pm is None:
        return None
    value = round(aqi) if aqi is not None else None
    category = ""
    if value is not None:
        if value <= 50:
            category = "Good"
        elif value <= 100:
            category = "Moderate"
        elif value <= 150:
            category = "Unhealthy for sensitive groups"
        elif value <= 200:
            category = "Unhealthy"
        elif value <= 300:
            category = "Very unhealthy"
        else:
            category = "Hazardous"
    return AirQuality(us_aqi=value, pm2_5=pm, category=category)


def _list_number(values: list[Any], index: int) -> float | None:
    return as_float(values[index]) if index < len(values) else None


def _list_text(values: list[Any], index: int) -> str:
    return safe_text(values[index]) if index < len(values) else ""


def _coordinates(query: str) -> tuple[float, float] | None:
    parts = query.split(",")
    if len(parts) != 2:
        return None
    try:
        latitude, longitude = (float(part.strip()) for part in parts)
    except ValueError:
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Coordinates must be latitude, longitude within the world.")
    return latitude, longitude


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
