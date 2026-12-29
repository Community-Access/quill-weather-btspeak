from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bt_weather.alert_sources import geometry_contains
from bt_weather.http import HttpError, get_json, query_url
from bt_weather.models import WeatherLocation
from bt_weather.recent_rain import recent_rain_detail_lines, recent_rain_lines
from bt_weather.stations import (
    Station,
    observation_source_line,
    select_reading,
    stations_from_json,
    terrain_elevation,
)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
NWS_URL = "https://api.weather.gov"
NHC_URL = "https://www.nhc.noaa.gov/CurrentStorms.json"
SPC_URL = "https://www.spc.noaa.gov/products/outlook/day{day}otlk_cat.lyr.geojson"
SPC_LABELS = {
    "TSTM": ("general thunderstorms, below severe levels", 0),
    "MRGL": ("marginal risk of severe storms", 1),
    "SLGT": ("slight risk of severe storms", 2),
    "ENH": ("enhanced risk of severe storms", 3),
    "MDT": ("moderate risk of severe storms", 4),
    "HIGH": ("high risk of severe storms", 5),
}

BEARINGS = (0, 45, 90, 135, 180, 225, 270, 315)
RINGS_KM = (40.0, 80.0)
EARTH_KM = 6371.0
WET_CODES = frozenset(range(51, 100))
POLLEN = (
    ("alder_pollen", "alder", 15, 90),
    ("birch_pollen", "birch", 15, 90),
    ("olive_pollen", "olive", 15, 90),
    ("grass_pollen", "grass", 20, 50),
    ("mugwort_pollen", "mugwort", 10, 50),
    ("ragweed_pollen", "ragweed", 10, 50),
)
DIRECTIONS = (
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


@dataclass(slots=True)
class AroundSample:
    bearing: float | None
    kilometres: float
    precipitation: float = 0.0
    snowfall: float = 0.0
    weather_code: int | None = None
    wind_kmh: float | None = None
    wind_from: float | None = None

    @property
    def wet(self) -> bool:
        return (
            self.precipitation > 0
            or self.snowfall > 0
            or (self.weather_code or 0) in WET_CODES
        )


@dataclass(slots=True)
class PollenLevels:
    levels: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class MarineConditions:
    wave_height_m: float | None = None
    wave_direction: float | None = None
    wave_period_s: float | None = None
    swell_height_m: float | None = None
    sea_temperature_c: float | None = None

    @property
    def has_data(self) -> bool:
        return any(
            value is not None
            for value in (
                self.wave_height_m,
                self.swell_height_m,
                self.sea_temperature_c,
            )
        )


@dataclass(slots=True)
class NwsProduct:
    code: str
    office: str
    issued: str
    text: str


@dataclass(slots=True)
class NwsReading:
    station: str = ""
    description: str = ""
    temperature_c: float | None = None
    wind_kmh: float | None = None
    gust_kmh: float | None = None
    wind_degrees: float | None = None
    humidity: float | None = None
    observed_at: str = ""
    station_id: str = ""
    distance_km: float | None = None
    elevation_m: float | None = None
    location_elevation_m: float | None = None

    @property
    def usable(self) -> bool:
        return bool(self.description) or any(
            value is not None for value in (self.temperature_c, self.wind_kmh, self.humidity)
        )


@dataclass(slots=True)
class TropicalStorm:
    name: str
    classification: str = ""
    latitude: float | None = None
    longitude: float | None = None
    wind_knots: float | None = None
    moving_degrees: float | None = None
    moving_mph: float | None = None


class KeylessExtrasProvider:
    def around(self, location: WeatherLocation, *, compact: bool = False) -> list[str]:
        points = around_points(location.latitude, location.longitude)
        raw = get_json(
            query_url(
                FORECAST_URL,
                {
                    "latitude": ",".join(f"{point[2]:.4f}" for point in points),
                    "longitude": ",".join(f"{point[3]:.4f}" for point in points),
                    "current": (
                        "precipitation,snowfall,weather_code,"
                        "wind_speed_10m,wind_direction_10m"
                    ),
                    "wind_speed_unit": "kmh",
                    "timezone": "auto",
                },
            )
        )
        return around_text(
            parse_around(raw, location),
            metric=False,
            compact=compact,
            expected_points=len(points),
        )

    def pollen(self, location: WeatherLocation, *, compact: bool = False) -> str | list[str]:
        if not in_europe(location.latitude, location.longitude):
            if compact:
                return [
                    "Pollen coverage: Europe only",
                    "No conclusion about pollen levels is available for this location.",
                ]
            return (
                "Pollen coverage is currently available for European locations. "
                "That does not mean there is no pollen at this location."
            )
        raw = get_json(
            query_url(
                AIR_QUALITY_URL,
                {
                    "latitude": location.latitude,
                    "longitude": location.longitude,
                    "current": ",".join(item[0] for item in POLLEN),
                    "timezone": "auto",
                },
            )
        )
        return pollen_text(parse_pollen(raw), compact=compact)

    def marine(self, location: WeatherLocation, *, compact: bool = False) -> str | list[str]:
        raw = get_json(
            query_url(
                MARINE_URL,
                {
                    "latitude": location.latitude,
                    "longitude": location.longitude,
                    "current": (
                        "wave_height,wave_direction,wave_period,"
                        "swell_wave_height,sea_surface_temperature"
                    ),
                    "timezone": "auto",
                },
            )
        )
        found = parse_marine(raw)
        if found is None:
            if compact:
                return [
                    "Marine conditions: unavailable",
                    "The point may be inland or outside the marine grid.",
                ]
            return (
                "Open-Meteo did not return marine data for this point. "
                "That may mean it is inland or outside the marine grid."
            )
        return marine_text(found, metric=False, compact=compact)

    def nws_product(self, location: WeatherLocation, code: str) -> str:
        if not _is_united_states(location.latitude, location.longitude):
            return "The National Weather Service forecaster text covers the United States."
        point = _nws_point(location)
        office = str(point.get("properties", {}).get("cwa", "")).strip()
        if not office:
            raise HttpError("The National Weather Service did not name a forecast office.")
        listing = get_json(f"{NWS_URL}/products/types/{code}/locations/{office}")
        entries = listing.get("@graph") if isinstance(listing, dict) else None
        if not entries or not isinstance(entries[0], dict) or not entries[0].get("id"):
            return product_name(code) + " is not available just now."
        identifier = str(entries[0]["id"])
        product = get_json(
            identifier
            if identifier.startswith("https://")
            else f"{NWS_URL}/products/{identifier}"
        )
        found = NwsProduct(
            code=code,
            office=office,
            issued=str(product.get("issuanceTime", "")) if isinstance(product, dict) else "",
            text=str(product.get("productText", "")) if isinstance(product, dict) else "",
        )
        return product_text(found)

    def latest_station(
        self,
        location: WeatherLocation,
        *,
        compact: bool = False,
        metric: bool = False,
        temperature_unit: str = "F",
        wind_unit: str = "mph",
    ) -> str:
        if not _is_united_states(location.latitude, location.longitude):
            if compact:
                return "Station coverage: U.S. National Weather Service only"
            return "National Weather Service station readings cover the United States."
        point = _nws_point(location)
        stations_url = str(point.get("properties", {}).get("observationStations", ""))
        if not stations_url:
            raise HttpError("The National Weather Service did not provide nearby stations.")
        stations = stations_from_json(get_json(stations_url), location.latitude, location.longitude)
        elevation = terrain_estimate(location) if stations else None

        def read(station: Station) -> NwsReading | None:
            try:
                raw = get_json(
                    f"{NWS_URL}/stations/{station.identifier}/observations/latest",
                    timeout=6,
                )
            except HttpError:
                return None
            reading = parse_station(raw, station.name, station.identifier)
            if not reading.usable:
                return None
            reading.station_id = station.identifier
            reading.distance_km = station.distance_km
            reading.elevation_m = station.elevation_m
            reading.location_elevation_m = elevation
            return reading

        chosen = select_reading(
            stations,
            elevation,
            read,
            observed_at=lambda reading: reading.observed_at,
            has_temperature=lambda reading: reading.temperature_c is not None,
        )
        if chosen is None:
            return "Current conditions are temporarily unavailable: no usable station observation."
        return station_text(
            chosen,
            compact=compact,
            metric=metric,
            time_zone=location.timezone,
            temperature_unit=temperature_unit,
            wind_unit=wind_unit,
        )

    def recent_rain(self, location: WeatherLocation, *, metric: bool = False) -> list[str]:
        return recent_rain_lines(location, inches=not metric)

    def recent_rain_details(
        self,
        location: WeatherLocation,
        *,
        metric: bool = False,
        end_hour: int | None = None,
    ) -> list[str]:
        return recent_rain_detail_lines(location, inches=not metric, end_hour=end_hour)

    def tropical_storms(
        self,
        location: WeatherLocation,
        *,
        compact: bool = False,
    ) -> str | list[str]:
        raw = get_json(NHC_URL)
        storms = parse_storms(raw)
        if not storms:
            if compact:
                return ["Active tropical storms: none reported"]
            return "The National Hurricane Center lists no active tropical storms."
        lines = [
            (
                f"Active tropical storms: {len(storms)}"
                if compact
                else f"The National Hurricane Center lists {len(storms)} active storm{'s' if len(storms) != 1 else ''}."
            )
        ]
        lines.extend(storm_text(storm, location, compact=compact) for storm in storms)
        lines.append("Storm positions are for awareness only, not for navigation.")
        return "\n".join(lines)

    def severe_outlook(
        self,
        location: WeatherLocation,
        *,
        compact: bool = False,
    ) -> str | list[str]:
        if not _is_united_states(location.latitude, location.longitude):
            if compact:
                return "Severe storm outlook coverage: United States only"
            return "The Storm Prediction Center severe-storm outlook covers the United States."
        found: list[str] = []
        for day in range(1, 4):
            raw = get_json(SPC_URL.format(day=day))
            label, level = outlook_at(
                raw,
                location.latitude,
                location.longitude,
            )
            words = SPC_LABELS.get(label, ("no thunderstorm risk in the outlook", -1))[0]
            if level < 1:
                found.append(f"Day {day}: {words}" if compact else f"Day {day}: {words}.")
            else:
                found.append(
                    f"Day {day}: {words}, level {level} of 5"
                    if compact
                    else f"Day {day}: {words}, level {level} of 5."
                )
        if compact:
            return ["Storm Prediction Center outlook", *found, "An outlook is not a warning."]
        return (
            "Storm Prediction Center outlook for your area. "
            + " ".join(found)
            + " An outlook is not a warning."
        )


def outlook_at(raw: object, latitude: float, longitude: float) -> tuple[str, int]:
    features = raw.get("features") if isinstance(raw, dict) else None
    best_label = ""
    best_level = -1
    for feature in features or []:
        if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
            continue
        label = str(feature["properties"].get("LABEL", "")).strip().upper()
        level = SPC_LABELS.get(label, ("", -1))[1]
        if level <= best_level:
            continue
        if geometry_contains(feature.get("geometry"), latitude, longitude):
            best_label, best_level = label, level
    return best_label, best_level


def _nws_point(location: WeatherLocation) -> dict[str, Any]:
    raw = get_json(f"{NWS_URL}/points/{location.latitude:.4f},{location.longitude:.4f}")
    if not isinstance(raw, dict):
        raise HttpError("The National Weather Service returned invalid point data.")
    return raw


def _is_united_states(latitude: float, longitude: float) -> bool:
    conus = 24.0 <= latitude <= 50.0 and -125.5 <= longitude <= -66.0
    alaska = 51.0 <= latitude <= 72.0 and (
        -180.0 <= longitude <= -129.0 or longitude >= 172.0
    )
    hawaii = 18.5 <= latitude <= 22.5 and -161.0 <= longitude <= -154.5
    islands = 17.5 <= latitude <= 18.7 and -67.5 <= longitude <= -64.5
    return conus or alaska or hawaii or islands


def offset(latitude: float, longitude: float, bearing: float, km: float) -> tuple[float, float]:
    lat1, lon1, direction = (
        math.radians(latitude),
        math.radians(longitude),
        math.radians(bearing),
    )
    distance = km / EARTH_KM
    lat2 = math.asin(
        math.sin(lat1) * math.cos(distance)
        + math.cos(lat1) * math.sin(distance) * math.cos(direction)
    )
    lon2 = lon1 + math.atan2(
        math.sin(direction) * math.sin(distance) * math.cos(lat1),
        math.cos(distance) - math.sin(lat1) * math.sin(lat2),
    )
    return math.degrees(lat2), (math.degrees(lon2) + 540) % 360 - 180


def around_points(latitude: float, longitude: float) -> list[tuple[float | None, float, float, float]]:
    result = [(None, 0.0, latitude, longitude)]
    for radius in RINGS_KM:
        for bearing in BEARINGS:
            lat, lon = offset(latitude, longitude, bearing, radius)
            result.append((float(bearing), radius, lat, lon))
    return result


def parse_around(raw: object, location: WeatherLocation) -> list[AroundSample]:
    replies = raw if isinstance(raw, list) else [raw]
    result: list[AroundSample] = []
    for point, reply in zip(
        around_points(location.latitude, location.longitude),
        replies,
        strict=False,
    ):
        current = reply.get("current") if isinstance(reply, dict) else None
        if not isinstance(current, dict):
            continue
        result.append(
            AroundSample(
                bearing=point[0],
                kilometres=point[1],
                precipitation=_number(current.get("precipitation")) or 0.0,
                snowfall=_number(current.get("snowfall")) or 0.0,
                weather_code=(
                    round(code)
                    if (code := _number(current.get("weather_code"))) is not None
                    else None
                ),
                wind_kmh=_number(current.get("wind_speed_10m")),
                wind_from=_number(current.get("wind_direction_10m")),
            )
        )
    return result


def around_text(
    samples: list[AroundSample],
    *,
    metric: bool,
    compact: bool = False,
    expected_points: int | None = None,
) -> list[str]:
    incomplete = expected_points is not None and len(samples) < expected_points
    here = next((sample for sample in samples if sample.bearing is None), None)
    lines: list[str] = []
    if here is not None:
        if compact:
            lines.append(f"Current nearby conditions: {_wet_name(here) if here.wet else 'dry'}")
        else:
            lines.append(f"{_wet_name(here)} here now." if here.wet else "Dry here now.")
    nearest: dict[float, AroundSample] = {}
    for sample in samples:
        if sample.bearing is None or not sample.wet:
            continue
        if sample.bearing not in nearest or sample.kilometres < nearest[sample.bearing].kilometres:
            nearest[sample.bearing] = sample
    if not nearest:
        if incomplete:
            lines.append(
                "Nearby precipitation: incomplete coverage; none reported at checked points."
                if compact
                else (
                    "Nearby precipitation could not be fully checked; no rain or snow was "
                    "reported at the available sample points."
                )
            )
        else:
            lines.append(
                f"Nearby precipitation: none within about {_distance(max(RINGS_KM), metric)}"
                if compact
                else f"No rain or snow within about {_distance(max(RINGS_KM), metric)} in any direction."
            )
        return lines
    for sample in sorted(nearest.values(), key=lambda item: (item.kilometres, item.bearing or 0)):
        line = (
            f"Nearby: {_wet_name(sample)}, {_distance(sample.kilometres, metric)} "
            f"{direction(sample.bearing or 0)}"
            if compact
            else (
                f"{_wet_name(sample)} {_distance(sample.kilometres, metric)} "
                f"{direction(sample.bearing or 0)}"
            )
        )
        movement = _movement(sample)
        lines.append(f"{line}, {movement}" if compact and movement else (
            f"{line}, {movement}." if movement else f"{line}."
        ))
    if compact:
        lines.append("Movement is estimated from local wind.")
    else:
        lines.append(
            "Movement is judged from the wind at each place, so treat it as a rough guide."
        )
    if incomplete:
        lines.append(
            "Nearby coverage is incomplete; some sample points were unavailable."
        )
    return lines


def _wet_name(sample: AroundSample) -> str:
    code = sample.weather_code or 0
    if code >= 95:
        return "Thunderstorms"
    if sample.snowfall > 0 or code in {71, 73, 75, 77, 85, 86}:
        return "Snow"
    if 51 <= code <= 57:
        return "Drizzle"
    if code in {66, 67}:
        return "Freezing rain"
    if 80 <= code <= 82:
        return "Showers"
    return "Rain"


def _movement(sample: AroundSample) -> str:
    if sample.bearing is None or sample.wind_from is None:
        return ""
    if sample.wind_kmh is not None and sample.wind_kmh < 6:
        return "barely moving"
    heading = (sample.wind_from + 180) % 360
    toward = (sample.bearing + 180) % 360
    difference = abs((heading - toward + 180) % 360 - 180)
    if difference <= 45:
        return "moving toward you"
    if difference >= 135:
        return "moving away"
    return f"moving {direction(heading)}"


def direction(degrees: float) -> str:
    return DIRECTIONS[int((degrees % 360) / 22.5 + 0.5) % 16]


def _distance(kilometres: float, metric: bool) -> str:
    if metric:
        return f"{round(kilometres)} kilometres"
    return f"{round(kilometres / 1.609344 / 5) * 5} miles"


def in_europe(latitude: float, longitude: float) -> bool:
    return 30 <= latitude <= 72 and -25 <= longitude <= 45


def parse_pollen(raw: object) -> PollenLevels | None:
    current = raw.get("current") if isinstance(raw, dict) else None
    levels = {
        name: value
        for key, name, _low, _high in POLLEN
        if (value := _number(current.get(key) if isinstance(current, dict) else None)) is not None
    }
    return PollenLevels(levels) if levels else None


def pollen_text(
    pollen: PollenLevels | None,
    *,
    compact: bool = False,
) -> str | list[str]:
    if pollen is None:
        if compact:
            return ["Pollen readings: unavailable"]
        return "No current pollen readings were returned."
    found: list[tuple[float, str]] = []
    for key, name, low, high in POLLEN:
        value = pollen.levels.get(name)
        if value is None or value < 1:
            continue
        level = "low" if value < low else "high" if value >= high else "moderate"
        found.append((value, f"{name} {level}"))
    if not found:
        if compact:
            return ["Pollen levels: none detected"]
        return "Pollen: none in the air right now."
    found.sort(reverse=True)
    if compact:
        return ["Pollen levels", *(f"{text}" for _value, text in found)]
    return "Pollen: " + ", ".join(text for _value, text in found) + "."


def parse_marine(raw: object) -> MarineConditions | None:
    current = raw.get("current") if isinstance(raw, dict) else None
    if not isinstance(current, dict):
        return None
    result = MarineConditions(
        wave_height_m=_number(current.get("wave_height")),
        wave_direction=_number(current.get("wave_direction")),
        wave_period_s=_number(current.get("wave_period")),
        swell_height_m=_number(current.get("swell_wave_height")),
        sea_temperature_c=_number(current.get("sea_surface_temperature")),
    )
    return result if result.has_data else None


def marine_text(
    marine: MarineConditions | None,
    *,
    metric: bool,
    compact: bool = False,
) -> str | list[str]:
    if marine is None:
        return ""
    pieces: list[str] = []
    if marine.wave_height_m is not None:
        if compact:
            pieces.append(f"Wave height: {_height(marine.wave_height_m, metric)}")
            if marine.wave_direction is not None:
                pieces.append(f"Wave direction: {direction(marine.wave_direction)}")
            if marine.wave_period_s:
                pieces.append(f"Wave period: {round(marine.wave_period_s)} seconds")
        else:
            wave = f"waves {_height(marine.wave_height_m, metric)}"
            if marine.wave_direction is not None:
                wave += f" from the {direction(marine.wave_direction)}"
            if marine.wave_period_s:
                wave += f" every {round(marine.wave_period_s)} seconds"
            pieces.append(wave)
    if marine.swell_height_m is not None:
        pieces.append(
            f"Swell height: {_height(marine.swell_height_m, metric)}"
            if compact
            else f"swell {_height(marine.swell_height_m, metric)}"
        )
    if marine.sea_temperature_c is not None:
        value = (
            marine.sea_temperature_c
            if metric
            else marine.sea_temperature_c * 9 / 5 + 32
        )
        pieces.append(
            f"Sea temperature: {round(value)} degrees"
            if compact
            else f"sea temperature {round(value)} degrees"
        )
    if compact:
        return ["Marine conditions", *pieces] if pieces else []
    return "Sea: " + ", ".join(pieces) + "." if pieces else ""


def _height(metres: float, metric: bool) -> str:
    if metric:
        return f"{metres:.1f} metres".replace(".0 ", " ")
    feet = round(metres * 3.281)
    return "1 foot" if feet == 1 else f"{feet} feet"


def product_name(code: str) -> str:
    return {
        "AFD": "Area Forecast Discussion",
        "HWO": "Hazardous Weather Outlook",
    }.get(code, "Forecast product")


def clean_product_text(text: str) -> str:
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    kept: list[str] = []
    for line in lines:
        stripped = line.strip()
        if re.fullmatch(r"[A-Z]{4}\d{2}\s+[A-Z]{4}\s+\d{6}.*", stripped):
            kept.append("")
            continue
        if stripped in {"&&", "$$", "$"}:
            kept.append("")
            continue
        heading = re.match(r"^\.([A-Z0-9 /,&'-]+?)\.\.\.(.*)$", stripped)
        if heading:
            kept.extend(["", heading.group(1).strip().capitalize() + "."])
            if heading.group(2).strip():
                kept.append(heading.group(2).strip())
            continue
        kept.append(stripped)
    paragraphs = [" ".join(part.split()) for part in "\n".join(kept).split("\n\n")]
    return re.sub(r"\s{2,}", " ", "\n\n".join(p for p in paragraphs if p)).strip()


def product_text(product: NwsProduct) -> str:
    title = f"{product_name(product.code)} from National Weather Service office {product.office}."
    if product.issued:
        title += f" Issued {product.issued}."
    body = clean_product_text(product.text)
    if not body:
        return title + " No product text was available."
    return title + "\n\n" + body


def parse_station(raw: object, station_name: str, station_id: str) -> NwsReading:
    props = raw.get("properties") if isinstance(raw, dict) else None
    if not isinstance(props, dict):
        return NwsReading(station=station_name or station_id)

    def value_and_unit(field: str) -> tuple[float | None, str]:
        item = props.get(field)
        if not isinstance(item, dict):
            return None, ""
        return _number(item.get("value")), str(item.get("unitCode", ""))

    temperature, unit = value_and_unit("temperature")
    if temperature is not None and "degF" in unit:
        temperature = (temperature - 32) * 5 / 9
    wind, wind_unit = value_and_unit("windSpeed")
    gust, gust_unit = value_and_unit("windGust")
    humidity, _ = value_and_unit("relativeHumidity")
    wind_degrees, _ = value_and_unit("windDirection")
    return NwsReading(
        station=station_name or station_id,
        description=str(props.get("textDescription", "")),
        temperature_c=temperature,
        wind_kmh=_speed_kmh(wind, wind_unit),
        gust_kmh=_speed_kmh(gust, gust_unit),
        wind_degrees=wind_degrees,
        humidity=humidity,
        observed_at=str(props.get("timestamp", "")),
    )


def _speed_kmh(value: float | None, unit: str) -> float | None:
    if value is None:
        return None
    return value * 3.6 if "m_s" in unit else value


def station_text(
    reading: NwsReading,
    *,
    compact: bool = False,
    metric: bool = False,
    time_zone: str = "",
    now: datetime | None = None,
    temperature_unit: str = "F",
    wind_unit: str = "mph",
) -> str:
    source = (
        observation_source_line(
            station_id=reading.station_id,
            station_name="" if reading.station == reading.station_id else reading.station,
            observed_at=reading.observed_at,
            distance_km=reading.distance_km,
            station_elevation_m=reading.elevation_m,
            location_elevation_m=reading.location_elevation_m,
            metric=metric,
            observed_when=friendly_observed(reading.observed_at, time_zone),
            now=now,
        )
        if reading.station_id
        else ""
    )
    lead = f"Right now at {reading.station}" if reading.station else "Right now at the nearest station"
    if reading.temperature_c is None:
        result = lead + " no usable temperature was reported just now."
        result = result if reading.wind_kmh is not None else result + " Wind was not reported."
        return f"{result}\n{source}" if source else result
    if compact:
        lines = [f"Station: {reading.station or 'nearest station'}"]
        lines.append(
            f"Temperature: {_station_temperature(reading.temperature_c, temperature_unit)}"
        )
        if reading.description:
            lines.append(f"Condition: {reading.description.lower()}")
        if reading.wind_kmh is not None:
            heading = direction(reading.wind_degrees) if reading.wind_degrees is not None else "unknown direction"
            lines.append(f"Wind: {heading}, {_station_speed(reading.wind_kmh, wind_unit)}")
        else:
            lines.append("Wind: not reported")
        if reading.gust_kmh is not None:
            lines.append(f"Gust: {_station_speed(reading.gust_kmh, wind_unit)}")
        if reading.humidity is not None:
            lines.append(f"Humidity: {round(reading.humidity)} percent")
        if source:
            lines.append(f"Source: {source}")
        elif reading.observed_at:
            lines.append(f"Observed: {reading.observed_at}")
        return "\n".join(lines)
    pieces = [_station_temperature(reading.temperature_c, temperature_unit)]
    if reading.description:
        pieces.append(reading.description.lower())
    if reading.wind_kmh is not None:
        heading = direction(reading.wind_degrees) + " " if reading.wind_degrees is not None else ""
        pieces.append(f"wind {heading}{_station_speed(reading.wind_kmh, wind_unit)}")
    else:
        pieces.append("wind not reported")
    sentence = lead + ": " + ", ".join(pieces) + "."
    if source:
        sentence += "\n" + source
    elif reading.observed_at:
        sentence += f" Observed {reading.observed_at}."
    return sentence


_SPEED_FROM_KMH = {
    "mph": (1 / 1.609344, "miles per hour"),
    "km/h": (1.0, "kilometers per hour"),
    "kts": (1 / 1.852, "knots"),
    "m/s": (1 / 3.6, "meters per second"),
}


def _station_temperature(celsius: float, unit: str) -> str:
    """A station temperature in the chosen scale (Settings, Temperature unit)."""
    if unit == "C":
        return f"{round(celsius)} degrees Celsius"
    return f"{round(celsius * 9 / 5 + 32)} degrees Fahrenheit"


def _station_speed(kmh: float, unit: str) -> str:
    """A station wind or gust speed in the chosen unit (Settings, Wind unit)."""
    factor, words = _SPEED_FROM_KMH.get(unit, _SPEED_FROM_KMH["mph"])
    return f"{round(kmh * factor)} {words}"


def friendly_observed(observed_at: str, time_zone: str = "") -> str:
    """'December 27 at 2:08 PM' in the place's time zone (else the device's), or ''."""
    try:
        moment = datetime.fromisoformat(observed_at)
    except (AttributeError, ValueError):
        return ""
    if moment.tzinfo is None:
        return ""
    try:
        local = moment.astimezone(ZoneInfo(time_zone)) if time_zone else moment.astimezone()
    except (ZoneInfoNotFoundError, ValueError):
        local = moment.astimezone()
    return f"{local:%B} {local.day} at {local.hour % 12 or 12}:{local:%M} {'AM' if local.hour < 12 else 'PM'}"


def terrain_estimate(location: WeatherLocation) -> float | None:
    """Open-Meteo's terrain height for the place, in metres; None when unknown."""
    try:
        raw = get_json(
            query_url(
                ELEVATION_URL,
                {"latitude": f"{location.latitude:.4f}", "longitude": f"{location.longitude:.4f}"},
            ),
            timeout=6,
        )
    except HttpError:
        return None
    values = raw.get("elevation") if isinstance(raw, dict) else None
    if not isinstance(values, list) or len(values) != 1:
        return None
    return terrain_elevation(values[0])


def parse_storms(raw: object) -> list[TropicalStorm]:
    values = raw.get("activeStorms") if isinstance(raw, dict) else None
    result: list[TropicalStorm] = []
    for value in values or []:
        if not isinstance(value, dict):
            continue
        result.append(
            TropicalStorm(
                name=str(value.get("name", "")),
                classification=str(value.get("classification", "")),
                latitude=_number(value.get("latitudeNumeric")),
                longitude=_number(value.get("longitudeNumeric")),
                wind_knots=_number(value.get("intensity")),
                moving_degrees=_number(value.get("movementDir")),
                moving_mph=_number(value.get("movementSpeed")),
            )
        )
    return result


def storm_text(
    storm: TropicalStorm,
    location: WeatherLocation,
    *,
    compact: bool = False,
) -> str:
    classes = {
        "TD": "Tropical Depression",
        "TS": "Tropical Storm",
        "HU": "Hurricane",
        "STD": "Subtropical Depression",
        "STS": "Subtropical Storm",
        "PTC": "Potential Tropical Cyclone",
        "TY": "Typhoon",
    }
    title = f"{classes.get(storm.classification, 'Tropical system')} {storm.name.title()}".strip()
    if storm.latitude is None or storm.longitude is None:
        return title + " is active; its position was not given."
    km = distance_km(location.latitude, location.longitude, storm.latitude, storm.longitude)
    miles = round(km / 1.609344)
    heading = direction(
        bearing(
            location.latitude,
            location.longitude,
            storm.latitude,
            storm.longitude,
        )
    )
    if compact:
        parts = [f"{title}: {miles:,} miles {heading}"]
        if storm.moving_degrees is not None and storm.moving_mph is not None:
            parts.append(
                f"Movement: {direction(storm.moving_degrees)}, "
                f"{round(storm.moving_mph)} miles per hour"
            )
        if storm.wind_knots:
            parts.append(f"Wind: {round(storm.wind_knots * 1.15078)} miles per hour")
        return "\n".join(parts)
    sentence = f"{title} is {miles:,} miles {heading} of you"
    if storm.moving_degrees is not None and storm.moving_mph is not None:
        sentence += (
            f", moving {direction(storm.moving_degrees)} "
            f"at {round(storm.moving_mph)} miles per hour"
        )
    if storm.wind_knots:
        sentence += f", with winds near {round(storm.wind_knots * 1.15078)} miles per hour"
    return sentence + "."


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    first, second = math.radians(lat1), math.radians(lat2)
    delta_lat, delta_lon = second - first, math.radians(lon2 - lon1)
    value = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(first) * math.cos(second) * math.sin(delta_lon / 2) ** 2
    )
    return EARTH_KM * 2 * math.asin(math.sqrt(min(1.0, value)))


def bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    first, second = math.radians(lat1), math.radians(lat2)
    delta = math.radians(lon2 - lon1)
    y = math.sin(delta) * math.cos(second)
    x = (
        math.cos(first) * math.sin(second)
        - math.sin(first) * math.cos(second) * math.cos(delta)
    )
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def _number(value: object) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
