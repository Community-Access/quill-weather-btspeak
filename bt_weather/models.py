from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class AlertStatus(StrEnum):
    CURRENT = "current"
    STALE = "stale"
    UNSUPPORTED = "unsupported"
    UNAVAILABLE = "unavailable"


class ReportStatus(StrEnum):
    CURRENT = "current"
    STALE = "stale"
    UNAVAILABLE = "unavailable"


@dataclass(slots=True)
class WeatherLocation:
    identifier: str
    name: str
    latitude: float
    longitude: float
    country_code: str = ""
    timezone: str = ""
    zone_id: str = ""

    @property
    def label(self) -> str:
        return self.name or f"{self.latitude:.4f}, {self.longitude:.4f}"


@dataclass(slots=True)
class CurrentConditions:
    temperature_f: float | None = None
    feels_like_f: float | None = None
    humidity_percent: float | None = None
    cloud_cover_percent: float | None = None
    pressure_inhg: float | None = None
    wind_speed_mph: float | None = None
    wind_gust_mph: float | None = None
    wind_direction_degrees: float | None = None
    condition: str = ""
    observed_at: str = ""


@dataclass(slots=True)
class HourlyPeriod:
    starts_at: str
    temperature_f: float | None
    precipitation_percent: float | None
    weather_code: int | None
    condition: str = ""


@dataclass(slots=True)
class DailyPeriod:
    date: str
    high_f: float | None
    low_f: float | None
    precipitation_percent: float | None
    weather_code: int | None
    sunrise: str = ""
    sunset: str = ""
    uv_index: float | None = None
    condition: str = ""


@dataclass(slots=True)
class AirQuality:
    us_aqi: int | None = None
    pm2_5: float | None = None
    category: str = ""


@dataclass(slots=True)
class WeatherAlert:
    identifier: str
    event: str
    severity: str = ""
    urgency: str = ""
    headline: str = ""
    description: str = ""
    instruction: str = ""
    area: str = ""
    sent: str = ""
    expires: str = ""
    source: str = "National Weather Service"

    @property
    def priority(self) -> int:
        value = (self.severity.lower(), self.urgency.lower())
        if value[0] == "extreme":
            return 0
        if value[0] == "severe":
            return 1
        if value[0] == "moderate":
            return 2
        if value[0] == "minor":
            return 3
        return 4


@dataclass(slots=True)
class SourceEvidence:
    name: str
    status: ReportStatus = ReportStatus.CURRENT
    checked_at: str = ""
    note: str = ""


@dataclass(slots=True)
class AlertEvidence:
    source: str
    status: AlertStatus
    checked_at: str = ""
    note: str = ""


@dataclass(slots=True)
class WeatherReport:
    location: WeatherLocation
    current: CurrentConditions | None
    hourly: list[HourlyPeriod] = field(default_factory=list)
    daily: list[DailyPeriod] = field(default_factory=list)
    alerts: list[WeatherAlert] = field(default_factory=list)
    air_quality: AirQuality | None = None
    report_evidence: SourceEvidence = field(
        default_factory=lambda: SourceEvidence(name="")
    )
    alert_evidence: AlertEvidence = field(
        default_factory=lambda: AlertEvidence(
            source="",
            status=AlertStatus.UNSUPPORTED,
        )
    )
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class LocationResult:
    locations: list[WeatherLocation] = field(default_factory=list)
    error: str = ""
    attribution: str = ""


def _optional_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def as_float(value: Any) -> float | None:
    return _optional_number(value)


def safe_text(value: Any) -> str:
    return value if isinstance(value, str) else ""
