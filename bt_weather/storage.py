from __future__ import annotations

import dataclasses
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from bt_weather.models import (
    AirQuality,
    AlertEvidence,
    AlertStatus,
    CurrentConditions,
    DailyPeriod,
    HourlyPeriod,
    ReportStatus,
    SourceEvidence,
    WeatherAlert,
    WeatherLocation,
    WeatherReport,
)

SCHEMA_VERSION = 1


@dataclasses.dataclass(slots=True)
class WeatherSettings:
    temperature_unit: str = "F"
    wind_unit: str = "mph"
    hourly_hours: int = 12
    daily_days: int = 7
    severity_floor: str = "all"
    alert_sound_enabled: bool = True
    alert_sound_repeats: int = 1
    history_years: int = 20
    report_style: str = "sentences"
    alert_browser_severity: str = ""
    alert_browser_category: str = ""
    alert_browser_event: str = ""
    alert_browser_text: str = ""
    show_uv_index: bool = True
    show_sun_times: bool = True
    show_moon: bool = True
    show_air_quality: bool = True
    show_local_time: bool = True
    muted_alert_events: list[str] = dataclasses.field(default_factory=list)

    def normalized(self) -> WeatherSettings:
        if self.temperature_unit not in {"F", "C"}:
            self.temperature_unit = "F"
        if self.wind_unit not in {"mph", "km/h", "kts", "m/s"}:
            self.wind_unit = "mph"
        self.hourly_hours = max(0, min(48, int(self.hourly_hours)))
        self.daily_days = max(1, min(10, int(self.daily_days)))
        if self.severity_floor not in {"all", "minor", "moderate", "severe", "extreme"}:
            self.severity_floor = "all"
        self.alert_sound_repeats = max(1, min(5, int(self.alert_sound_repeats)))
        self.history_years = max(1, min(85, int(self.history_years)))
        self.muted_alert_events = [
            str(event).strip().casefold()
            for event in self.muted_alert_events
            if str(event).strip()
        ]
        if self.report_style not in {"sentences", "compact"}:
            self.report_style = "sentences"
        if self.alert_browser_severity not in {
            "",
            "extreme",
            "severe",
            "moderate",
            "minor",
            "unknown",
        }:
            self.alert_browser_severity = ""
        self.alert_browser_category = str(self.alert_browser_category).strip()
        self.alert_browser_event = str(self.alert_browser_event).strip()
        self.alert_browser_text = str(self.alert_browser_text).strip()
        return self


class WeatherStore:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.locations_path = data_dir / "weather-locations.json"
        self.settings_path = data_dir / "weather-settings.json"
        self.report_path = data_dir / "weather-report.json"
        self.cache_path = data_dir / "weather-cache-status.json"
        self.notified_path = data_dir / "weather-notified-alerts.json"
        self.release_state_path = data_dir / "weather-release-state.json"

    def load_locations(self) -> tuple[list[WeatherLocation], str]:
        raw = self._read_json(self.locations_path, default={})
        locations: list[WeatherLocation] = []
        if isinstance(raw, dict) and isinstance(raw.get("locations"), list):
            for value in raw["locations"]:
                location = location_from_dict(value)
                if location is not None:
                    locations.append(location)
        primary = raw.get("primary_id", "") if isinstance(raw, dict) else ""
        if not any(item.identifier == primary for item in locations):
            primary = locations[0].identifier if locations else ""
        return locations, str(primary)

    def save_locations(
        self,
        locations: list[WeatherLocation],
        primary_id: str,
    ) -> None:
        write_json_atomic(
            self.locations_path,
            {
                "version": SCHEMA_VERSION,
                "primary_id": primary_id,
                "locations": [dataclasses.asdict(item) for item in locations],
            },
        )

    def load_settings(self) -> WeatherSettings:
        raw = self._read_json(self.settings_path, default={})
        settings = WeatherSettings()
        if not isinstance(raw, dict):
            return settings
        for field in dataclasses.fields(settings):
            name = field.name
            value = raw.get(name)
            current = getattr(settings, name)
            if (isinstance(value, type(current)) and not isinstance(value, bool)) or (
                isinstance(current, bool) and isinstance(value, bool)
            ):
                setattr(settings, name, value)
        return settings.normalized()

    def save_settings(self, settings: WeatherSettings) -> None:
        settings.normalized()
        write_json_atomic(
            self.settings_path,
            {
                "version": SCHEMA_VERSION,
                **dataclasses.asdict(settings),
            },
        )

    def load_report(self) -> WeatherReport | None:
        raw = self._read_json(self.report_path, default=None)
        return report_from_dict(raw)

    def save_report(self, report: WeatherReport) -> None:
        write_json_atomic(
            self.report_path,
            {
                "version": SCHEMA_VERSION,
                "report": report_to_dict(report),
            },
        )

    def save_provider_status(
        self,
        *,
        report_source: str,
        report_status: str,
        alert_source: str,
        alert_status: str,
        checked_at: str,
        note: str = "",
    ) -> None:
        write_json_atomic(
            self.cache_path,
            {
                "version": SCHEMA_VERSION,
                "report_source": report_source,
                "report_status": report_status,
                "alert_source": alert_source,
                "alert_status": alert_status,
                "checked_at": checked_at,
                "note": note,
            },
        )

    def load_provider_status(self) -> dict[str, Any]:
        raw = self._read_json(self.cache_path, default={})
        return raw if isinstance(raw, dict) else {}

    def load_notified_alert_ids(self) -> set[str]:
        raw = self._read_json(self.notified_path, default=[])
        if not isinstance(raw, list):
            return set()
        return {str(item) for item in raw if isinstance(item, str) and item}

    def save_notified_alert_ids(self, identifiers: set[str]) -> None:
        write_json_atomic(self.notified_path, sorted(identifiers)[-500:])

    def load_seen_release_version(self) -> str:
        raw = self._read_json(self.release_state_path, default={})
        if not isinstance(raw, dict):
            return ""
        version = raw.get("seen_version", "")
        return version if isinstance(version, str) else ""

    def save_seen_release_version(self, version: str) -> None:
        if not version or version.strip() != version:
            raise ValueError("A release version must be a non-empty trimmed string.")
        write_json_atomic(
            self.release_state_path,
            {"version": SCHEMA_VERSION, "seen_version": version},
        )

    @staticmethod
    def _read_json(path: Path, *, default: Any) -> Any:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"{path.name} could not be read safely.") from error


def write_json_atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def location_from_dict(raw: object) -> WeatherLocation | None:
    if not isinstance(raw, dict):
        return None
    try:
        latitude = float(raw["latitude"])
        longitude = float(raw["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None
    identifier = str(raw.get("identifier", "")).strip()
    name = str(raw.get("name", "")).strip()
    if not identifier or not name:
        return None
    zone_id = str(raw.get("zone_id", "")).strip().upper()
    if zone_id and not re.fullmatch(r"[A-Z]{2}[CZ]\d{3}", zone_id):
        return None
    return WeatherLocation(
        identifier=identifier,
        name=name,
        latitude=latitude,
        longitude=longitude,
        country_code=str(raw.get("country_code", "")),
        timezone=str(raw.get("timezone", "")),
        zone_id=zone_id,
    )


def report_to_dict(report: WeatherReport) -> dict[str, Any]:
    return {
        "location": dataclasses.asdict(report.location),
        "current": dataclasses.asdict(report.current) if report.current else None,
        "hourly": [dataclasses.asdict(item) for item in report.hourly],
        "daily": [dataclasses.asdict(item) for item in report.daily],
        "alerts": [dataclasses.asdict(item) for item in report.alerts],
        "air_quality": dataclasses.asdict(report.air_quality) if report.air_quality else None,
        "report_evidence": dataclasses.asdict(report.report_evidence),
        "alert_evidence": dataclasses.asdict(report.alert_evidence),
        "warnings": list(report.warnings),
    }


def report_from_dict(raw: object) -> WeatherReport | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("report"), dict):
        return None
    value = raw["report"]
    location = location_from_dict(value.get("location"))
    if location is None:
        return None

    current = None
    if isinstance(value.get("current"), dict):
        try:
            current = CurrentConditions(**value["current"])
        except (TypeError, ValueError):
            return None

    try:
        hourly = [
            HourlyPeriod(**item)
            for item in value.get("hourly", [])
            if isinstance(item, dict)
        ]
        daily = [
            DailyPeriod(**item)
            for item in value.get("daily", [])
            if isinstance(item, dict)
        ]
        alerts = [
            WeatherAlert(**item)
            for item in value.get("alerts", [])
            if isinstance(item, dict)
        ]
        air_raw = value.get("air_quality")
        air_quality = None
        if isinstance(air_raw, dict):
            try:
                air_quality = AirQuality(**air_raw)
            except TypeError:
                pass
        report_raw = value.get("report_evidence", {})
        alert_raw = value.get("alert_evidence", {})
        report_evidence = SourceEvidence(
            name=str(report_raw.get("name", "")),
            status=ReportStatus(str(report_raw.get("status", ReportStatus.CURRENT))),
            checked_at=str(report_raw.get("checked_at", "")),
            note=str(report_raw.get("note", "")),
        )
        alert_evidence = AlertEvidence(
            source=str(alert_raw.get("source", "")),
            status=AlertStatus(str(alert_raw.get("status", AlertStatus.UNSUPPORTED))),
            checked_at=str(alert_raw.get("checked_at", "")),
            note=str(alert_raw.get("note", "")),
        )
    except (TypeError, ValueError):
        return None

    warnings = value.get("warnings", [])
    return WeatherReport(
        location=location,
        current=current,
        hourly=hourly,
        daily=daily,
        alerts=alerts,
        air_quality=air_quality,
        report_evidence=report_evidence,
        alert_evidence=alert_evidence,
        warnings=[str(item) for item in warnings] if isinstance(warnings, list) else [],
    )
