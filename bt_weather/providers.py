from __future__ import annotations

import dataclasses
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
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
from bt_weather.storage import location_from_dict, write_json_atomic
from bt_weather.weather_codes import describe


class WeatherProvider(Protocol):
    def search_locations(self, query: str) -> LocationResult: ...

    def refresh(self, location: WeatherLocation) -> WeatherReport: ...


class OpenMeteoNwsProvider:
    GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
    FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
    NWS_ALERT_URL = "https://api.weather.gov/alerts/active"
    AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
    NWS_ZONE_URL = "https://api.weather.gov/zones"
    ZIP_LOOKUP_URL = "https://api.zippopotam.us/us/"
    NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
    _NOMINATIM_TIMEOUT = 6
    _NOMINATIM_INTERVAL_SECONDS = 1.0
    _NOMINATIM_CACHE_TTL = 30 * 24 * 60 * 60
    _NOMINATIM_EMPTY_TTL = 6 * 60 * 60
    _NOMINATIM_CACHE_LIMIT = 100

    def __init__(self, cache_path: Path | None = None) -> None:
        self.nominatim_cache_path = cache_path
        self._nominatim_cache: dict[str, tuple[float, list[WeatherLocation]]] = {}
        self._nominatim_last_request = 0.0
        self._nominatim_cache_loaded = False

    def search_locations(self, query: str) -> LocationResult:
        text = query.strip()
        if not text:
            return LocationResult(error="Enter a location.")
        zone_code = _zone_code(text)
        if zone_code:
            return self._search_zone(zone_code)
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
        us_zip_search = len(text) == 5 and text.isascii() and text.isdigit()
        last_error: HttpError | None = None
        try:
            places = self._search_nominatim(text)
        except HttpError as error:
            last_error = error
            places = []
        except (TypeError, ValueError) as error:
            return LocationResult(error=str(error))

        if places and not us_zip_search:
            return LocationResult(
                locations=places,
                attribution="© OpenStreetMap contributors",
            )
        if us_zip_search and (not places or not any(item.country_code == "US" for item in places)):
            try:
                fallback = self._search_us_zip(text)
            except HttpError as error:
                fallback = None
                if error.status != 404:
                    last_error = error
            if fallback is not None:
                if any(
                    item.country_code == "US"
                    and abs(item.latitude - fallback.latitude) < 0.0001
                    and abs(item.longitude - fallback.longitude) < 0.0001
                    for item in places
                ):
                    return LocationResult(
                        locations=places,
                        attribution="© OpenStreetMap contributors",
                    )
                return LocationResult(
                    locations=[*places, fallback],
                    attribution=(
                        "© OpenStreetMap contributors and Zippopotam.us"
                        if places
                        else "Zippopotam.us"
                    ),
                )
            if places:
                return LocationResult(
                    locations=places,
                    attribution="© OpenStreetMap contributors",
                )
        if places:
            return LocationResult(
                locations=places,
                attribution="© OpenStreetMap contributors",
            )

        candidates = [text]
        if "," in text:
            candidates.append(text.partition(",")[0].strip())
        words = text.split()
        if len(words) > 1:
            candidates.append(words[0])
        seen: set[str] = set()
        for candidate in candidates:
            if not candidate or candidate.casefold() in seen:
                continue
            seen.add(candidate.casefold())
            try:
                raw = get_json(
                    query_url(
                        self.GEOCODE_URL,
                        {
                            "name": candidate,
                            "count": 8,
                            "language": "en",
                            "format": "json",
                        },
                    ),
                    timeout=self._NOMINATIM_TIMEOUT,
                )
                locations = parse_locations(raw)
                if locations:
                    return LocationResult(
                        locations=locations,
                        attribution="Open-Meteo geocoding",
                    )
            except HttpError as error:
                last_error = error
                break
        if last_error is not None:
            return LocationResult(error=str(last_error))
        return LocationResult()

    def _search_nominatim(self, query: str) -> list[WeatherLocation]:
        self._load_nominatim_cache()
        key = " ".join(query.split()).casefold()
        now = time.time()
        cached = self._nominatim_cache.get(key)
        if cached is not None:
            checked_at, locations = cached
            ttl = self._NOMINATIM_CACHE_TTL if locations else self._NOMINATIM_EMPTY_TTL
            if now - checked_at <= ttl:
                self._nominatim_cache.pop(key)
                self._nominatim_cache[key] = cached
                return [dataclasses.replace(location) for location in locations]
            self._nominatim_cache.pop(key)

        elapsed = now - self._nominatim_last_request
        if self._nominatim_last_request and elapsed < self._NOMINATIM_INTERVAL_SECONDS:
            time.sleep(self._NOMINATIM_INTERVAL_SECONDS - max(0.0, elapsed))
        self._nominatim_last_request = time.time()
        url = query_url(
            self.NOMINATIM_URL,
            {
                "q": query,
                "format": "jsonv2",
                "limit": 8,
                "addressdetails": 1,
                "accept-language": "en",
            },
        )
        try:
            raw = get_json(url, timeout=self._NOMINATIM_TIMEOUT)
        except HttpError:
            self._save_nominatim_cache()
            raise
        locations = parse_nominatim_locations(raw, query)
        self._nominatim_cache[key] = (time.time(), locations)
        while len(self._nominatim_cache) > self._NOMINATIM_CACHE_LIMIT:
            self._nominatim_cache.pop(next(iter(self._nominatim_cache)))
        self._save_nominatim_cache()
        return [dataclasses.replace(location) for location in locations]

    def _load_nominatim_cache(self) -> None:
        if self._nominatim_cache_loaded:
            return
        path = self.nominatim_cache_path
        if path is None:
            self._nominatim_cache_loaded = True
            return
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self._nominatim_cache_loaded = True
            return
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("The saved location-search cache could not be read.") from error
        if (
            not isinstance(raw, dict)
            or raw.get("version") != 1
            or not isinstance(raw.get("entries"), dict)
        ):
            raise ValueError("The saved location-search cache has an invalid format.")
        last_request = raw.get("last_request_at", 0)
        if isinstance(last_request, bool) or not isinstance(last_request, (int, float)):
            raise TypeError("The saved location-search rate limit has an invalid format.")
        self._nominatim_last_request = float(last_request)
        now = time.time()
        for key, entry in raw["entries"].items():
            if (
                not isinstance(key, str)
                or not isinstance(entry, dict)
                or isinstance(entry.get("checked_at"), bool)
                or not isinstance(entry.get("checked_at"), (int, float))
                or not isinstance(entry.get("locations"), list)
            ):
                raise TypeError("The saved location-search cache has an invalid entry.")
            checked_at = float(entry["checked_at"])
            ttl = (
                self._NOMINATIM_CACHE_TTL
                if entry["locations"]
                else self._NOMINATIM_EMPTY_TTL
            )
            if now - checked_at > ttl:
                continue
            locations = [
                location_from_dict(value)
                for value in entry["locations"]
            ]
            if any(location is None for location in locations):
                raise ValueError("The saved location-search cache has an invalid place.")
            self._nominatim_cache[key] = (
                checked_at,
                [location for location in locations if location is not None],
            )
        self._nominatim_cache_loaded = True

    def _save_nominatim_cache(self) -> None:
        path = self.nominatim_cache_path
        if path is None:
            return
        try:
            write_json_atomic(
                path,
                {
                    "version": 1,
                    "last_request_at": self._nominatim_last_request,
                    "entries": {
                        key: {
                            "checked_at": checked_at,
                            "locations": [dataclasses.asdict(item) for item in locations],
                        }
                        for key, (checked_at, locations) in self._nominatim_cache.items()
                    },
                },
            )
        except OSError as error:
            raise HttpError("The location-search cache could not be saved.") from error

    def _search_us_zip(self, postal_code: str) -> WeatherLocation | None:
        raw = get_json(
            f"{self.ZIP_LOOKUP_URL}{postal_code}",
            timeout=self._NOMINATIM_TIMEOUT,
        )
        places = raw.get("places") if isinstance(raw, dict) else None
        if not isinstance(places, list) or not places or not isinstance(places[0], dict):
            return None
        place = places[0]
        latitude = _number_or_text(place.get("latitude"))
        longitude = _number_or_text(place.get("longitude"))
        if (
            latitude is None
            or longitude is None
            or not (-90 <= latitude <= 90 and -180 <= longitude <= 180)
        ):
            return None
        city = safe_text(place.get("place name"))
        state = safe_text(place.get("state abbreviation") or place.get("state"))
        return WeatherLocation(
            identifier=f"zip-{postal_code}",
            name=", ".join(part for part in (city, state, "US") if part),
            latitude=latitude,
            longitude=longitude,
            country_code="US",
        )

    def _search_zone(self, code: str) -> LocationResult:
        kind = "county" if code[2] == "C" else "forecast"
        try:
            raw = get_json(f"{self.NWS_ZONE_URL}/{kind}/{code}")
        except HttpError as error:
            if error.status == 404:
                return LocationResult(
                    error=f"{code} is not a National Weather Service zone or county."
                )
            return LocationResult(error=f"Could not look up {code}: {error}")
        properties = raw.get("properties") if isinstance(raw, dict) else None
        name = safe_text(properties.get("name")) if isinstance(properties, dict) else ""
        centre = _zone_geometry_center(raw.get("geometry") if isinstance(raw, dict) else None)
        if not name or centre is None:
            return LocationResult(
                error=f"The Weather Service did not provide usable details for {code}."
            )
        state = safe_text(properties.get("state")) if isinstance(properties, dict) else ""
        label = ", ".join(part for part in (name, state or code[:2]) if part)
        label += f" ({'county' if code[2] == 'C' else 'forecast zone'} {code})"
        return LocationResult(
            locations=[
                WeatherLocation(
                    identifier=f"nws-zone-{code}",
                    name=label,
                    latitude=round(centre[0], 4),
                    longitude=round(centre[1], 4),
                    country_code="US",
                    zone_id=code,
                )
            ],
            attribution="National Weather Service",
        )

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
            if location.zone_id:
                raw = get_json(
                    query_url(
                        self.NWS_ALERT_URL,
                        {"zone": location.zone_id.strip().upper()},
                    )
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


def parse_nominatim_locations(raw: object, query: str) -> list[WeatherLocation]:
    if not isinstance(raw, list):
        return []
    postal_query = re.fullmatch(r"\d{4,6}", query.strip())
    wanted_postcode = re.sub(r"\s+", "", query) if postal_query else ""
    found: list[WeatherLocation] = []
    for index, value in enumerate(raw[:8]):
        if not isinstance(value, dict):
            continue
        address = value.get("address")
        address = address if isinstance(address, dict) else {}
        latitude = _number_or_text(value.get("lat"))
        longitude = _number_or_text(value.get("lon"))
        if (
            latitude is None
            or longitude is None
            or not (-90 <= latitude <= 90 and -180 <= longitude <= 180)
        ):
            continue
        postcode = safe_text(address.get("postcode"))
        normalized_postcode = re.sub(r"\s+", "", postcode)
        address_type = safe_text(value.get("addresstype") or value.get("type")).casefold()
        if postal_query and normalized_postcode != wanted_postcode and address_type != "postcode":
            continue
        address_place = next(
            (
                safe_text(address.get(field))
                for field in ("city", "town", "village", "municipality", "suburb", "county")
                if safe_text(address.get(field))
            ),
            "",
        )
        street = " ".join(
            part
            for part in (
                safe_text(address.get("house_number")),
                safe_text(address.get("road")),
            )
            if part
        )
        place_name = safe_text(value.get("name")) or street or address_place
        if not place_name:
            place_name = safe_text(value.get("display_name")).partition(",")[0].strip()
        state = safe_text(
            address.get("state")
            or address.get("state_district")
            or address.get("province")
            or address.get("region")
        )
        country = safe_text(address.get("country"))
        country_code = safe_text(address.get("country_code")).upper()
        parts: list[str] = []
        for part in (place_name, state, country or country_code):
            if part and part.casefold() not in {item.casefold() for item in parts}:
                parts.append(part)
        if postal_query:
            label = f"{query.strip()} - {', '.join(parts)}" if parts else query.strip()
        else:
            label = ", ".join(parts)
        if not label:
            continue
        candidate = WeatherLocation(
            identifier=f"nominatim-{index + 1}-{latitude:.4f}-{longitude:.4f}",
            name=label,
            latitude=latitude,
            longitude=longitude,
            country_code=country_code,
        )
        if any(
            abs(item.latitude - latitude) < 1e-5
            and abs(item.longitude - longitude) < 1e-5
            for item in found
        ):
            continue
        found.append(candidate)
    if postal_query and len(query.strip()) == 5:
        found.sort(key=lambda item: item.country_code != "US")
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


def _zone_code(query: str) -> str:
    match = re.fullmatch(r"\s*([A-Za-z]{2}[CZ]\d{3})\s*", query, flags=re.IGNORECASE)
    return match.group(1).upper() if match else ""


def _number_or_text(value: Any) -> float | None:
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            return None
    return as_float(value)


def _zone_geometry_center(geometry: object) -> tuple[float, float] | None:
    if not isinstance(geometry, dict):
        return None
    kind = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if kind == "Polygon":
        polygons = [coordinates]
    elif kind == "MultiPolygon":
        polygons = coordinates
    else:
        return None
    if not isinstance(polygons, list):
        return None
    points: list[tuple[float, float]] = []
    for polygon in polygons:
        if not isinstance(polygon, list):
            continue
        for ring in polygon:
            if not isinstance(ring, list):
                continue
            for point in ring:
                if not isinstance(point, list) or len(point) < 2:
                    continue
                longitude = as_float(point[0])
                latitude = as_float(point[1])
                if (
                    latitude is not None
                    and longitude is not None
                    and -90 <= latitude <= 90
                    and -180 <= longitude <= 180
                ):
                    points.append((latitude, longitude))
    if not points:
        return None
    south = min(point[0] for point in points)
    north = max(point[0] for point in points)
    west = min(point[1] for point in points)
    east = max(point[1] for point in points)
    return (south + north) / 2, (west + east) / 2


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
