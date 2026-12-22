from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from bt_weather.http import query_url
from bt_weather.models import WeatherAlert

ECCC_URL = "https://api.weather.gc.ca/collections/weather-alerts/items"
_SEVERITY = ("Minor", "Moderate", "Severe", "Extreme")
_COLOUR = {"yellow": "Moderate", "orange": "Severe", "red": "Extreme"}
_IMPACT = {"minor": "Minor", "moderate": "Moderate", "high": "Severe", "extreme": "Extreme"}
_TYPE = {"warning": "Severe", "watch": "Moderate", "advisory": "Minor", "statement": "Minor"}
_ENDED = {"ended", "cancelled", "canceled"}


def canada_url(latitude: float, longitude: float) -> str:
    half = 0.005
    bbox = f"{longitude - half:.5f},{latitude - half:.5f},{longitude + half:.5f},{latitude + half:.5f}"
    return query_url(ECCC_URL, {"f": "json", "limit": 100, "bbox": bbox})


def parse_canadian_alerts(
    raw: object,
    latitude: float | None,
    longitude: float | None,
) -> list[WeatherAlert]:
    features = raw.get("features") if isinstance(raw, dict) else None
    found: dict[str, WeatherAlert] = {}
    now = datetime.now(UTC)
    for feature in features or []:
        if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
            continue
        properties = feature["properties"]
        if str(properties.get("status_en") or "").strip().lower() in _ENDED:
            continue
        expires = _time(properties.get("expiration_datetime"))
        if expires is not None and expires <= now:
            continue
        geometry = feature.get("geometry")
        if (
            geometry is not None
            and latitude is not None
            and longitude is not None
            and not geometry_contains(geometry, latitude, longitude)
        ):
            continue
        name = str(
            properties.get("alert_name_en")
            or properties.get("alert_short_name_en")
            or ""
        ).strip()
        if not name:
            continue
        identifier = str(feature.get("id") or properties.get("feature_id") or "")
        if not identifier:
            continue
        place = str(properties.get("feature_name_en") or "").strip()
        province = str(properties.get("province") or "").strip()
        area = ", ".join(part for part in (place, province) if part)
        event = " ".join(part[:1].upper() + part[1:].lower() for part in name.split())
        found.setdefault(
            identifier,
            WeatherAlert(
                identifier=identifier,
                event=event,
                severity=_severity(properties),
                urgency="Future"
                if str(properties.get("alert_type") or "").lower() == "watch"
                else "Expected",
                headline=f"{event}, {area}" if area else event,
                description=str(properties.get("alert_text_en") or ""),
                area=area,
                sent=str(properties.get("publication_datetime") or ""),
                expires=str(properties.get("expiration_datetime") or ""),
                source="Environment and Climate Change Canada",
            ),
        )
    return sorted(found.values(), key=lambda alert: alert.priority)


def _severity(properties: dict[str, Any]) -> str:
    colour = str(properties.get("risk_colour_en") or "").strip().lower()
    impact = str(properties.get("impact_en") or "").strip().lower()
    kind = str(properties.get("alert_type") or "").strip().lower()
    choices = [
        _COLOUR.get(colour),
        _IMPACT.get(impact),
        None if colour else _TYPE.get(kind),
    ]
    ranked = [choice for choice in choices if choice in _SEVERITY]
    return max(ranked, key=_SEVERITY.index) if ranked else "Minor"


def _time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def geometry_contains(geometry: object, latitude: float, longitude: float) -> bool:
    if not isinstance(geometry, dict):
        return False
    kind = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if kind == "Polygon":
        return _polygon_contains(coordinates, latitude, longitude)
    if kind == "MultiPolygon" and isinstance(coordinates, list):
        return any(
            _polygon_contains(polygon, latitude, longitude)
            for polygon in coordinates
        )
    if kind == "Point" and isinstance(coordinates, list) and len(coordinates) >= 2:
        try:
            return (
                abs(float(coordinates[1]) - latitude) <= 0.001
                and abs(float(coordinates[0]) - longitude) <= 0.001
            )
        except (TypeError, ValueError):
            return False
    return False


def _polygon_contains(polygon: object, latitude: float, longitude: float) -> bool:
    if not isinstance(polygon, list) or not polygon:
        return False
    outer = _ring(polygon[0], latitude, longitude)
    if not outer:
        return False
    for hole in polygon[1:]:
        if _ring(hole, latitude, longitude):
            return False
    return True


def _ring(raw: object, latitude: float, longitude: float) -> bool:
    if not isinstance(raw, list) or len(raw) < 3:
        return False
    ring: list[tuple[float, float]] = []
    for item in raw:
        if not isinstance(item, list) or len(item) < 2:
            return False
        try:
            ring.append((float(item[0]), float(item[1])))
        except (TypeError, ValueError):
            return False
    inside = False
    previous = ring[-1]
    for current in ring:
        x1, y1 = previous
        x2, y2 = current
        intersects = (y1 > latitude) != (y2 > latitude)
        if intersects and longitude < (x2 - x1) * (latitude - y1) / (y2 - y1) + x1:
            inside = not inside
        previous = current
    return inside
