"""Recent Rain: NOAA MRMS precipitation estimates and nearby CoCoRaHS gauges.

Ported from Quill Weather 3.2.1 to 3.2.4 build 3 (logic and wording only).

Three outcomes stay distinct: a measured estimate (liquid equivalent, not a
rain-only or snowfall-depth product), a valid zero, and unavailable. A negative
or null pixel means no coverage, never zero precipitation, and the accumulated
estimates do not supply precipitation type.

Units: the radar-only ImageServer mosaics and the gauge-informed Pass 2 grid
both hold millimeters. The ImageServer's description says inches, but its
pixels are raw MRMS millimeters (checked live in Seattle on 2026-12-26, where
reading them as inches said 6.80 inches of rain for a quarter-inch day).

Every estimate line starts with its product, so one line heard on its own
still says which of NOAA's two estimates it is.
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bt_weather.http import HttpError, get_bytes, get_json, query_url
from bt_weather.models import WeatherLocation

MRMS_URL = "https://mapservices.weather.noaa.gov/raster/rest/services/obs/mrms_qpe/ImageServer/"
STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
TILER_POINT_URL = "https://planetarycomputer.microsoft.com/api/data/v1/item/point"
COCORAHS_URL = "https://data.cocorahs.org/cocorahs/export/exportreports.aspx"
PASS2_COLLECTION = "noaa-mrms-qpe-24h-pass2"

GAUGE_PRODUCT = "Gauge-informed NOAA MRMS estimate"
RADAR_PRODUCT = "Radar-only NOAA MRMS estimate"
GAUGE_HEADING = "Nearby volunteer precipitation gauges (CoCoRaHS)"
COCORAHS = "CoCoRaHS, the Community Collaborative Rain, Hail and Snow Network"
NO_COVERAGE_STATUS = "NOAA MRMS 24-hour Pass 2 reported missing or no-coverage data."
WINDOW_CHOICES = {
    "latest": "Current latest available",
    "0": "12 AM local",
    "7": "7 AM local",
    "10": "10 AM local",
}

_NAMES = {"conus_QPE_01H": 1, "conus_QPE_24H": 24}
_MAX_AGE = timedelta(minutes=85)
_UNREACHABLE = "NOAA's precipitation estimates could not be reached just now"
_NO_COVERAGE = "NOAA has no precipitation estimate for this exact location"
_ZONE_WORDS = {
    "EST": "Eastern time",
    "EDT": "Eastern time",
    "CST": "Central time",
    "CDT": "Central time",
    "MST": "Mountain time",
    "MDT": "Mountain time",
    "PST": "Pacific time",
    "PDT": "Pacific time",
    "AKST": "Alaska time",
    "AKDT": "Alaska time",
    "HST": "Hawaii time",
    "HDT": "Hawaii time",
}
STATE_CODES = {
    "alabama": "AL",
    "alaska": "AK",
    "arizona": "AZ",
    "arkansas": "AR",
    "california": "CA",
    "colorado": "CO",
    "connecticut": "CT",
    "delaware": "DE",
    "district of columbia": "DC",
    "florida": "FL",
    "georgia": "GA",
    "hawaii": "HI",
    "idaho": "ID",
    "illinois": "IL",
    "indiana": "IN",
    "iowa": "IA",
    "kansas": "KS",
    "kentucky": "KY",
    "louisiana": "LA",
    "maine": "ME",
    "maryland": "MD",
    "massachusetts": "MA",
    "michigan": "MI",
    "minnesota": "MN",
    "mississippi": "MS",
    "missouri": "MO",
    "montana": "MT",
    "nebraska": "NE",
    "nevada": "NV",
    "new hampshire": "NH",
    "new jersey": "NJ",
    "new mexico": "NM",
    "new york": "NY",
    "north carolina": "NC",
    "north dakota": "ND",
    "ohio": "OH",
    "oklahoma": "OK",
    "oregon": "OR",
    "pennsylvania": "PA",
    "rhode island": "RI",
    "south carolina": "SC",
    "south dakota": "SD",
    "tennessee": "TN",
    "texas": "TX",
    "utah": "UT",
    "vermont": "VT",
    "virginia": "VA",
    "washington": "WA",
    "west virginia": "WV",
    "wisconsin": "WI",
    "wyoming": "WY",
}
STATES = frozenset(STATE_CODES.values())


@dataclass(frozen=True, slots=True)
class Raster:
    hours: int
    object_id: int
    ending: datetime


@dataclass(frozen=True, slots=True)
class MultiSensorEstimate:
    """One NOAA MRMS 24-hour gauge-informed (Pass 2) point value."""

    item_id: str
    ending: datetime
    raw_mm: float

    @property
    def inches(self) -> float:
        return self.raw_mm / 25.4


@dataclass(frozen=True, slots=True)
class RainEvidence:
    """Everything one Recent Rain fetch learned, for the summary and the details."""

    rows: dict[int, tuple[Raster, float | None]]
    pass2: MultiSensorEstimate | None
    pass2_status: str
    radar_status: str
    requested_end: datetime | None = None


def source_label(names: list[str]) -> str:
    """'Source: A' or 'Sources: A and B'."""
    items: list[str] = []
    for name in names:
        if name and name not in items:
            items.append(name)
    if not items:
        return ""
    joined = items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"
    return f"{'Sources' if len(items) > 1 else 'Source'}: {joined}"


def in_coverage(location: WeatherLocation) -> bool:
    """The MRMS estimates used here cover the contiguous United States."""
    return 24 <= location.latitude <= 50 and -125 <= location.longitude <= -66


# -- NOAA radar-only mosaics -------------------------------------------------


def rasters_for_point(data: object, now: datetime) -> dict[int, Raster]:
    """Pick exact named mosaics; reject ambiguous, stale or future periods."""
    if not isinstance(data, dict) or not isinstance(items := data.get("features"), list):
        return {}
    result: dict[int, Raster] = {}
    ambiguous: set[int] = set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(attrs := item.get("attributes"), dict):
            continue
        name = attrs.get("name")
        identifier = attrs.get("objectid")
        timestamp = attrs.get("idp_validendtime")
        if (
            not isinstance(name, str)
            or name not in _NAMES
            or type(identifier) is not int
            or identifier <= 0
            or type(timestamp) is not int
        ):
            continue
        try:
            end = datetime.fromtimestamp(timestamp / 1000, UTC)
        except (OverflowError, OSError, ValueError):
            continue
        if not timedelta(0) <= now - end <= _MAX_AGE:
            continue
        hours = _NAMES[name]
        prior = result.get(hours)
        if prior is None or end > prior.ending:
            result[hours] = Raster(hours, identifier, end)
            ambiguous.discard(hours)
        elif end == prior.ending and identifier != prior.object_id:
            ambiguous.add(hours)
    return {hours: row for hours, row in result.items() if hours not in ambiguous}


def parse_pixel(data: object, raster: Raster) -> float | None:
    """Take only a raw, finite, nonnegative pixel from the requested raster."""
    if not isinstance(data, dict) or "error" in data:
        return None
    catalog = data.get("catalogItems")
    features = catalog.get("features") if isinstance(catalog, dict) else None
    if not isinstance(features, list) or len(features) != 1:
        return None
    row = features[0]
    attrs = row.get("attributes") if isinstance(row, dict) else None
    if not isinstance(attrs, dict) or attrs.get("objectid") != raster.object_id:
        return None
    if attrs.get("idp_validendtime") != round(raster.ending.timestamp() * 1000):
        return None
    raw = data.get("value")
    if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
        return None
    try:
        value = float(raw)
    except (ValueError, OverflowError):
        return None
    return value if math.isfinite(value) and 0 <= value <= 1500 else None


def _read_pixel(location: WeatherLocation, raster: Raster) -> float | None:
    geometry = {"x": location.longitude, "y": location.latitude, "spatialReference": {"wkid": 4326}}
    lock = {"mosaicMethod": "esriMosaicLockRaster", "lockRasterIds": [raster.object_id]}
    try:
        data = get_json(
            query_url(
                MRMS_URL + "identify",
                {
                    "f": "pjson",
                    "geometry": json.dumps(geometry, separators=(",", ":")),
                    "geometryType": "esriGeometryPoint",
                    "mosaicRule": json.dumps(lock, separators=(",", ":")),
                    "returnGeometry": "false",
                    "returnCatalogItems": "true",
                },
            )
        )
    except HttpError:
        return None
    return parse_pixel(data, raster)


def radar_rows(
    location: WeatherLocation, now: datetime
) -> tuple[dict[int, tuple[Raster, float | None]], str]:
    try:
        data = get_json(
            query_url(
                MRMS_URL + "query",
                {
                    "where": "1=1",
                    "outFields": "objectid,name,gis_subset,idp_validendtime",
                    "returnGeometry": "false",
                    "f": "pjson",
                },
            )
        )
    except HttpError:
        return {}, "The NOAA MRMS radar service could not be reached."
    records = rasters_for_point(data, now)
    if not records:
        return {}, "NOAA MRMS radar had no current 1-hour or 24-hour mosaic."
    rows = {raster.hours: (raster, _read_pixel(location, raster)) for raster in records.values()}
    if all(value is None for _raster, value in rows.values()):
        return rows, "NOAA MRMS radar returned no radar value for this location."
    return rows, ""


# -- NOAA gauge-informed Pass 2 ---------------------------------------------


def _utc_stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _stac_search(window: str) -> object:
    try:
        return get_json(
            query_url(
                STAC_SEARCH_URL,
                {"collections": PASS2_COLLECTION, "datetime": window, "limit": "100"},
            )
        )
    except HttpError:
        return None


def conus_features(data: object) -> list[dict[str, object]]:
    if not isinstance(data, dict) or not isinstance(features := data.get("features"), list):
        return []
    conus: list[dict[str, object]] = []
    for feature in features:
        if not isinstance(feature, dict):
            continue
        properties = feature.get("properties")
        assets = feature.get("assets")
        if (
            isinstance(properties, dict)
            and properties.get("noaa_mrms_qpe:region") == "CONUS"
            and isinstance(assets, dict)
            and isinstance(assets.get("cog"), dict)
        ):
            conus.append(feature)
    return conus


def feature_end(feature: dict[str, object]) -> datetime | None:
    properties = feature.get("properties")
    stamp = properties.get("datetime") if isinstance(properties, dict) else None
    if not isinstance(stamp, str):
        return None
    try:
        end = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return end.astimezone(UTC) if end.tzinfo is not None else None


def parse_point_value(point: object) -> tuple[float | None, str]:
    """A tiler point answer: millimeters, or why there is no usable value."""
    if not isinstance(point, dict) or not isinstance(values := point.get("values"), list):
        return None, "NOAA MRMS 24-hour Pass 2 returned no point value."
    if len(values) != 1 or isinstance(values[0], bool):
        return None, "NOAA MRMS 24-hour Pass 2 returned an ambiguous point value."
    if values[0] is None:
        # A masked (nodata) pixel comes back as null: no coverage, not "no rain".
        return None, NO_COVERAGE_STATUS
    try:
        raw_mm = float(values[0])
    except (TypeError, ValueError, OverflowError):
        return None, "NOAA MRMS 24-hour Pass 2 returned an unreadable point value."
    if not math.isfinite(raw_mm) or raw_mm < 0:
        return None, NO_COVERAGE_STATUS
    if raw_mm > 1500:
        return None, "NOAA MRMS 24-hour Pass 2 returned an implausible point value."
    return raw_mm, ""


def _sample_feature(
    location: WeatherLocation, feature: dict[str, object]
) -> tuple[MultiSensorEstimate | None, str]:
    actual_end = feature_end(feature)
    assets = feature.get("assets")
    if actual_end is None or not isinstance(assets, dict):
        return None, "NOAA MRMS 24-hour Pass 2 item metadata was incomplete."
    cog = assets.get("cog")
    if not isinstance(cog, dict) or not isinstance(cog.get("href"), str):
        return None, "NOAA MRMS 24-hour Pass 2 had no point-readable COG."
    item_id = str(feature.get("id") or "")
    url = query_url(
        f"{TILER_POINT_URL}/{location.longitude:.6f},{location.latitude:.6f}",
        {"collection": PASS2_COLLECTION, "item": item_id, "assets": "cog"},
    )
    try:
        point = get_json(url)
    except HttpError:
        return None, "NOAA MRMS 24-hour Pass 2 could not be sampled."
    raw_mm, status = parse_point_value(point)
    if raw_mm is None:
        return None, status
    return MultiSensorEstimate(item_id, actual_end, raw_mm), ""


def sample_multi_sensor(
    location: WeatherLocation, end: datetime
) -> tuple[MultiSensorEstimate | None, str]:
    features = conus_features(_stac_search(_utc_stamp(end)))
    if len(features) != 1:
        return None, "No exact NOAA MRMS 24-hour Pass 2 item was available for this end time."
    return _sample_feature(location, features[0])


def latest_multi_sensor(
    location: WeatherLocation, now: datetime
) -> tuple[MultiSensorEstimate | None, str]:
    data = _stac_search(f"{_utc_stamp(now - timedelta(hours=24))}/{_utc_stamp(now)}")
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        return None, "NOAA MRMS 24-hour Pass 2 data was unavailable."
    candidates = conus_features(data)
    if not candidates:
        return None, "NOAA MRMS 24-hour Pass 2 data was unavailable for CONUS."
    candidates.sort(key=lambda item: feature_end(item) or datetime.min.replace(tzinfo=UTC))
    return _sample_feature(location, candidates[-1])


def gather_evidence(
    location: WeatherLocation,
    *,
    end_utc: datetime | None = None,
    now: datetime | None = None,
) -> RainEvidence:
    """Fetch the radar mosaics and the Pass 2 estimate once (network)."""
    moment = now or datetime.now(UTC)
    rows, radar_status = radar_rows(location, moment)
    if end_utc is not None:
        requested = end_utc.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        pass2, pass2_status = sample_multi_sensor(location, requested)
        return RainEvidence(rows, pass2, pass2_status, radar_status, requested)
    pass2, pass2_status = latest_multi_sensor(location, moment)
    return RainEvidence(rows, pass2, pass2_status, radar_status)


def window_end_utc(hour: int, time_zone: str, now: datetime | None = None) -> datetime:
    """The latest finished 24-hour window ending at ``hour`` local time.

    Pass 2 is published about two hours after its window ends, so a window
    ending later than that today means yesterday's.
    """
    try:
        zone = ZoneInfo(time_zone) if time_zone else UTC
    except (ZoneInfoNotFoundError, ValueError):
        zone = UTC
    local_now = (now or datetime.now(UTC)).astimezone(zone)
    local_end = local_now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if local_end > local_now - timedelta(hours=2):
        local_end -= timedelta(days=1)
    return local_end.astimezone(UTC)


# -- wording -----------------------------------------------------------------


def plain_reason(pass2_status: str, radar_status: str) -> str:
    """Why nothing could be said, in words a listener can act on."""
    statuses = (pass2_status, radar_status)
    if any("could not be" in s or "data was unavailable" in s for s in statuses):
        return f"{_UNREACHABLE}. Try Recent Rain again from More Weather."
    if any("coverage" in s or "no radar value" in s for s in statuses):
        return f"{_NO_COVERAGE}."
    return "NOAA's precipitation estimates for this location could not be read."


def local_end_phrase(end: datetime, time_zone: str) -> str:
    if not time_zone:
        return f"{end:%Y-%m-%d %H:%M} UTC"
    try:
        zone = ZoneInfo(time_zone)
        local = end.astimezone(zone)
    except (ZoneInfoNotFoundError, ValueError):
        return f"{end:%Y-%m-%d %H:%M} UTC"
    suffix = "AM" if local.hour < 12 else "PM"
    hour = local.hour % 12 or 12
    abbreviation = local.tzname() or ""
    spoken_zone = _ZONE_WORDS.get(abbreviation) or abbreviation or time_zone
    return f"{hour}:{local.minute:02d} {suffix} {spoken_zone} on {local:%B} {local.day}, {local.year}"


def format_rain_amount(amount: float, *, inches: bool) -> str:
    """Wording that distinguishes zero, trace and positive values."""
    if amount == 0:
        return "zero inches" if inches else "zero millimeters"
    if inches:
        if amount < 0.01:
            return "a trace, less than 0.01 inches"
        return f"{amount:.2f} inches"
    if amount < 0.1:
        return "a trace, less than 0.1 millimeters"
    return f"{amount:.1f} millimeters"


def precipitation_phrase(amount: float, *, inches: bool) -> str:
    """An estimated amount is liquid equivalent, never a precipitation-type claim."""
    if amount == 0:
        return "no measurable precipitation estimated"
    return f"{format_rain_amount(amount, inches=inches)} of liquid-equivalent precipitation"


def _window_sentence(
    product: str, amount_mm: float, ending: datetime, time_zone: str, inches: bool
) -> str:
    end = local_end_phrase(ending, time_zone)
    amount = amount_mm / 25.4 if inches else amount_mm
    if amount == 0:
        return f"{product}: no measurable precipitation in the 24 hours ending {end}."
    formatted = format_rain_amount(amount, inches=inches)
    if formatted.startswith("a trace"):
        return (
            f"{product}: only a trace of liquid-equivalent precipitation, "
            f"{formatted[len('a trace, '):]}, in the 24 hours ending {end}."
        )
    return (
        f"{product}: about {formatted} of liquid-equivalent precipitation "
        f"in the 24 hours ending {end}."
    )


def describe_rain(
    location: str,
    evidence: RainEvidence,
    *,
    inches: bool,
    time_zone: str = "",
) -> list[str]:
    """The Recent Rain summary. Radar values are millimeters, like Pass 2's."""
    rows, pass2, requested_end = evidence.rows, evidence.pass2, evidence.requested_end
    lines = [f"{location}."]
    radar_24 = rows.get(24)
    radar_24_mm = radar_24[1] if radar_24 is not None else None
    pass2_fits = pass2 is not None and (requested_end is None or pass2.ending == requested_end)
    headline_from_radar = False
    if pass2 is not None and pass2_fits:
        lines.append(_window_sentence(GAUGE_PRODUCT, pass2.raw_mm, pass2.ending, time_zone, inches))
    elif pass2 is not None:
        amount = pass2.inches if inches else pass2.raw_mm
        lines.append(
            f"{GAUGE_PRODUCT}, nearest 24-hour window: "
            f"{precipitation_phrase(amount, inches=inches)}, ending "
            f"{local_end_phrase(pass2.ending, time_zone)}, not the requested ending."
        )
    elif radar_24 is not None and radar_24_mm is not None and requested_end is None:
        headline_from_radar = True
        lines.append(
            _window_sentence(RADAR_PRODUCT, radar_24_mm, radar_24[0].ending, time_zone, inches)
        )
    elif not any(value is not None for _raster, value in rows.values()):
        # Nothing at all: one line, not three that each say "unavailable".
        lines.append(
            "Recent rain is unavailable. "
            + plain_reason(evidence.pass2_status, evidence.radar_status)
        )
        return lines
    else:
        lines.append(f"{GAUGE_PRODUCT}, 24 hours: unavailable.")
    radar_shown = False
    for hours in (1, 24):
        if hours == 24 and headline_from_radar:
            radar_shown = True
            continue
        window = "hour" if hours == 1 else "24 hours"
        row = rows.get(hours)
        value = row[1] if row is not None else None
        if row is None or value is None:
            lines.append(f"{RADAR_PRODUCT}, {window}: unavailable.")
            continue
        radar_shown = True
        amount = value / 25.4 if inches else value
        lines.append(
            f"{RADAR_PRODUCT}, {window} ending {local_end_phrase(row[0].ending, time_zone)}: "
            f"{precipitation_phrase(amount, inches=inches)}."
        )
    if pass2 is not None and radar_24 is not None and radar_24_mm is not None:
        if pass2.ending != radar_24[0].ending:
            if pass2.raw_mm != radar_24_mm:
                lines.append("The radar and gauge-informed totals cover different hours.")
        elif abs(pass2.raw_mm - radar_24_mm) >= 12.7:
            lines.append(
                "The gauge-informed and radar-only estimates differ materially "
                "for the same 24-hour window; both values are shown in details."
            )
    used = []
    if pass2 is not None:
        used.append("NOAA's gauge-informed estimate")
    if radar_shown:
        used.append("NOAA radar estimates")
    if used:
        lines.append(
            "Precipitation type is not available from these estimates; snowfall depth is unknown."
        )
        lines.append(f"{source_label(used)}. Estimates, not forecasts.")
    return lines


def _coordinate_basis(location: WeatherLocation) -> str:
    name = location.name.strip()
    if len(name) == 5 and name.isdigit():
        return "ZIP-center approximation"
    return "Resolved place coordinate"


def rain_details(
    location: WeatherLocation,
    evidence: RainEvidence,
    *,
    inches: bool,
    time_zone: str = "",
) -> list[str]:
    """Rain Details: place, coordinates, products, windows and raw values."""
    pass2, requested = evidence.pass2, evidence.requested_end
    lines = [
        f"Resolved place: {location.label}",
        f"Coordinate basis: {_coordinate_basis(location)}",
        f"Sampled coordinates: {location.latitude:.6f}, {location.longitude:.6f}",
        ("NOAA QPE is liquid-equivalent precipitation. These rasters do not supply precipitation "
        "type or snowfall depth; a covered zero is not missing data."),
        "Source: NOAA MRMS Multi-Sensor QPE 24-Hour Pass 2",
        "Product: Gauge-informed 24-hour liquid-equivalent precipitation accumulation",
    ]
    if pass2 is not None:
        displayed = pass2.inches if inches else pass2.raw_mm
        lines.extend([
            f"Raster ID: {pass2.item_id}",
            "Accumulation window: 24 hours",
            f"Gauge-informed local valid time: {local_end_phrase(pass2.ending, time_zone)}",
            f"Gauge-informed UTC valid time: {pass2.ending:%Y-%m-%d %H:%M} UTC",
            f"Gauge-informed raw value: {pass2.raw_mm:.6f} millimeters",
            f"Gauge-informed displayed value: {format_rain_amount(displayed, inches=inches)}",
            "Source units: millimeters; source latency: approximately 2 hours",
            "Coverage: CONUS; missing values: negative COG nodata values",
        ])
        if requested is not None and pass2.ending != requested:
            lines.append(
                f"Mismatched window: requested {requested:%Y-%m-%d %H:%M} UTC; "
                f"available item ends {pass2.ending:%Y-%m-%d %H:%M} UTC."
            )
    else:
        lines.extend([
            "Raster ID: unavailable",
            "Accumulation window: requested 24-hour window",
            "Gauge-informed local valid time: unavailable",
            "Gauge-informed UTC valid time: unavailable",
            "Gauge-informed raw value: unavailable",
            "Gauge-informed displayed value: unavailable",
        ])
        if evidence.pass2_status:
            lines.append(evidence.pass2_status)
    for hours in (1, 24):
        row = evidence.rows.get(hours)
        if row is None or row[1] is None:
            reason = f" ({evidence.radar_status})" if evidence.radar_status else ""
            lines.append(f"Radar-only {hours}-hour estimate: unavailable{reason}")
            continue
        raster, radar_raw = row
        displayed = radar_raw / 25.4 if inches else radar_raw
        lines.append(
            f"Radar-only {hours}-hour estimate: source NOAA MRMS conus_QPE_{hours:02d}H "
            f"(raster ID {raster.object_id}); "
            f"raw and source unit: {radar_raw:.6f} millimeters; "
            f"displayed: {format_rain_amount(displayed, inches=inches)}; "
            f"UTC valid time: {raster.ending:%Y-%m-%d %H:%M} UTC; "
            f"local valid time: {local_end_phrase(raster.ending, time_zone)}."
        )
    return lines


# -- CoCoRaHS volunteer gauges ----------------------------------------------


def state_code(location: WeatherLocation) -> str:
    """The U.S. state for a saved place, from its zone code or its name."""
    if location.country_code.upper() not in {"", "US"}:
        return ""
    zone_state = location.zone_id[:2].upper()
    if zone_state in STATES:
        return zone_state
    parts = [part.strip() for part in location.name.split(",")]
    for part in parts[1:] or parts:
        code = STATE_CODES.get(part.casefold(), part.upper())
        if code in STATES:
            return code
    return ""


def _measurement(value: str | None) -> float | str | None:
    """A CSV value is inches, the explicit trace marker, or missing/invalid."""
    raw = (value or "").strip().upper()
    if raw == "T":
        return "T"
    try:
        amount = float(raw)
    except ValueError:
        return None
    return amount if math.isfinite(amount) and 0 <= amount <= 1000 else None


def _liquid_amount(value: float | str | None, *, inches: bool) -> str:
    if value is None:
        return "not reported"
    if value == "T":
        return "trace"
    assert isinstance(value, float)
    return format_rain_amount(value if inches else value * 25.4, inches=inches)


def _snowfall_depth(value: float | str | None, *, inches: bool) -> str:
    if value is None:
        return "not reported"
    if value == "T":
        return "trace"
    assert isinstance(value, float)
    if value == 0:
        return "zero (observer reported no new snowfall)"
    unit = "inches" if inches else "centimeters"
    depth = value if inches else value * 2.54
    if depth < 0.1:
        return f"less than 0.1 {unit}"
    return f"{depth:.1f}".rstrip("0").rstrip(".") + f" {unit}"


def _bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    first, second = math.radians(lat1), math.radians(lat2)
    delta = math.radians(lon2 - lon1)
    y = math.sin(delta) * math.cos(second)
    x = math.cos(first) * math.sin(second) - math.sin(first) * math.cos(second) * math.cos(delta)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def _direction_word(degrees: float) -> str:
    points = (
        "north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest",
    )
    return points[int(((degrees % 360) + 22.5) // 45) % 8]


def nearby_gauge_lines(
    body: str, place: WeatherLocation, *, state: str, inches: bool
) -> list[str]:
    from bt_weather.extras import distance_km

    reports: dict[str, tuple[datetime, float, str]] = {}
    reader = csv.DictReader(body.splitlines(), skipinitialspace=True)
    required = {
        "StationNumber",
        "StationName",
        "ObservationDate",
        "ObservationTime",
        "Latitude",
        "Longitude",
        "TotalPrecipAmt",
    }
    if not required.issubset(reader.fieldnames or ()):
        raise ValueError("CoCoRaHS export did not contain the daily observation columns.")
    for row in reader:
        try:
            station = row["StationNumber"].strip()
            if not station.startswith(f"{state}-"):
                continue
            observed = datetime.strptime(
                f"{row['ObservationDate']} {row['ObservationTime']}", "%Y-%m-%d %I:%M %p"
            )
            lat, lon = float(row["Latitude"]), float(row["Longitude"])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue
            total = _measurement(row.get("TotalPrecipAmt"))
            snow = _measurement(row.get("NewSnowDepth"))
            snow_water = _measurement(row.get("NewSnowSWE"))
            # New snowfall can be reported while the gauge total is missing.
            # Keep that evidence; snowpack depth is not new snowfall.
            if total is None and snow is None and snow_water is None:
                continue
            amount = (
                f"Total liquid-equivalent precipitation: {_liquid_amount(total, inches=inches)}."
            )
            snowfall = f"New snowfall depth: {_snowfall_depth(snow, inches=inches)}."
            if snow_water is not None:
                snowfall += (
                    f" New snow water equivalent: {_liquid_amount(snow_water, inches=inches)}."
                )
        except (AttributeError, TypeError, ValueError):
            continue
        km = distance_km(place.latitude, place.longitude, lat, lon)
        if km > 40 or (station in reports and observed <= reports[station][0]):
            continue
        direction = _direction_word(_bearing(place.latitude, place.longitude, lat, lon))
        distance = f"{km / 1.609344:.1f} miles" if inches else f"{km:.1f} kilometers"
        where = f"{distance} {direction}" if km >= 0.1 else "at the selected location"
        reports[station] = (
            observed,
            km,
            (f"{row['StationName'] or station} ({station}), {where}. "
            f"{amount} {snowfall} Observed {observed:%B} {observed.day}, {observed.year} at "
            f"{observed.hour % 12 or 12}:{observed:%M %p} station local time."),
        )
    if not reports:
        return []
    latest_day = max(report[0].date() for report in reports.values())
    same_day = (report for report in reports.values() if report[0].date() == latest_day)
    return [report[2] for report in sorted(same_day, key=lambda report: report[1])[:3]]


def nearby_gauge_report(
    place: WeatherLocation,
    *,
    inches: bool,
    time_zone: str,
    today: datetime | None = None,
) -> list[str]:
    """An independently labelled snapshot of nearby volunteer gauge reports."""
    state = state_code(place)
    if not state:
        return []
    try:
        zone = ZoneInfo(time_zone) if time_zone else UTC
    except (ZoneInfoNotFoundError, ValueError):
        zone = UTC
    day = (today or datetime.now(UTC)).astimezone(zone).date()
    url = query_url(
        COCORAHS_URL,
        {
            "ReportType": "Daily",
            "Format": "CSV",
            "State": state,
            "StartDate": (day - timedelta(days=1)).isoformat(),
            "EndDate": day.isoformat(),
        },
    )
    try:
        body = get_bytes(url, accept="text/csv", timeout=10, max_bytes=8_000_000)
        lines = nearby_gauge_lines(
            body.decode("utf-8-sig", errors="replace"), place, state=state, inches=inches
        )
    except (HttpError, ValueError):
        return [GAUGE_HEADING, "CoCoRaHS observations are temporarily unavailable."]
    if not lines:
        return [GAUGE_HEADING, f"No nearby daily CoCoRaHS reports were found in {state}."]
    return [
        GAUGE_HEADING,
        ("Daily gauge totals may include rain and melted snow. New snowfall depth is a separate "
        "reported measurement; missing snow data does not mean zero. Observation times can "
        "differ from NOAA's."),
        *lines,
        f"{source_label([COCORAHS])} (volunteer observers).",
    ]


# -- the two views ------------------------------------------------------------


NOT_COVERED = (
    "Recent rain is not available for this location. NOAA's estimates cover the contiguous "
    "United States."
)


def recent_rain_lines(location: WeatherLocation, *, inches: bool) -> list[str]:
    """The Recent Rain view: NOAA estimates, then nearby volunteer gauges."""
    if not in_coverage(location):
        return [NOT_COVERED]
    evidence = gather_evidence(location)
    lines = describe_rain(location.label, evidence, inches=inches, time_zone=location.timezone)
    gauges = nearby_gauge_report(location, inches=inches, time_zone=location.timezone)
    return [*lines, "", *gauges] if gauges else lines


def recent_rain_detail_lines(
    location: WeatherLocation,
    *,
    inches: bool,
    end_hour: int | None = None,
) -> list[str]:
    """Rain Details for the latest window, or for one ending at a local hour."""
    if not in_coverage(location):
        return ["Recent rain details are not available outside the contiguous United States."]
    end = None if end_hour is None else window_end_utc(end_hour, location.timezone)
    evidence = gather_evidence(location, end_utc=end)
    lines = rain_details(location, evidence, inches=inches, time_zone=location.timezone)
    gauges = nearby_gauge_report(location, inches=inches, time_zone=location.timezone)
    if gauges:
        lines.extend([
            "",
            ("Daily gauge snapshot; its observation times are independent of the selected "
            "NOAA window."),
            *gauges,
        ])
    return lines
