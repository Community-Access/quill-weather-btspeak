"""1.0.1: Recent Rain (NOAA MRMS and CoCoRaHS) and representative NWS stations."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from bt_weather import recent_rain
from bt_weather.extras import KeylessExtrasProvider, NwsReading, station_text
from bt_weather.fixtures import FixtureExtrasProvider
from bt_weather.http import HttpError
from bt_weather.models import WeatherLocation
from bt_weather.recent_rain import (
    GAUGE_HEADING,
    GAUGE_PRODUCT,
    RADAR_PRODUCT,
    MultiSensorEstimate,
    RainEvidence,
    Raster,
    describe_rain,
    format_rain_amount,
    nearby_gauge_lines,
    parse_pixel,
    parse_point_value,
    rain_details,
    rasters_for_point,
    state_code,
    window_end_utc,
)
from bt_weather.stations import (
    Station,
    observation_source_line,
    select_reading,
    stations_from_json,
)


def _has_zones() -> bool:
    try:
        ZoneInfo("America/New_York")
    except ZoneInfoNotFoundError:
        return False
    return True


# BT Speak ships the system time-zone database; a bare Windows Python may not.
needs_zones = pytest.mark.skipif(not _has_zones(), reason="no IANA time-zone database")

NOW = datetime(2026, 12, 27, 14, 30, tzinfo=UTC)
END = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)
ASHEVILLE = WeatherLocation(
    identifier="1",
    name="Asheville, North Carolina, US",
    latitude=35.5951,
    longitude=-82.5515,
    country_code="US",
    timezone="America/New_York",
)


def _estimate_lines(lines: list[str]) -> list[str]:
    return [line for line in lines if "estimate" in line and "NOAA MRMS" in line]


def test_every_estimate_line_starts_with_its_product() -> None:
    evidence = RainEvidence(
        rows={1: (Raster(1, 11, END), 0.0), 24: (Raster(24, 12, END), 10.668)},
        pass2=MultiSensorEstimate("item-1", END, 10.668),
        pass2_status="",
        radar_status="",
    )
    lines = describe_rain("Asheville", evidence, inches=True)
    estimates = _estimate_lines(lines)
    assert len(estimates) == 3
    assert all(line.startswith((GAUGE_PRODUCT, RADAR_PRODUCT)) for line in estimates)
    assert lines[1] == (
        "Gauge-informed NOAA MRMS estimate: about 0.42 inches of liquid-equivalent "
        "precipitation in the 24 hours ending 2026-12-27 12:00 UTC."
    )
    assert "Radar-only NOAA MRMS estimate, hour ending" in lines[2]
    assert "no measurable precipitation estimated" in lines[2]
    assert "Precipitation type is not available from these estimates; snowfall depth is unknown." in lines
    assert lines[-1] == (
        "Sources: NOAA's gauge-informed estimate and NOAA radar estimates. "
        "Estimates, not forecasts."
    )


def test_dry_day_is_no_measurable_precipitation_not_unavailable() -> None:
    evidence = RainEvidence(
        rows={24: (Raster(24, 12, END), 0.0)},
        pass2=MultiSensorEstimate("item-1", END, 0.0),
        pass2_status="",
        radar_status="",
    )
    lines = describe_rain("Tucson", evidence, inches=True, time_zone="America/Phoenix")
    assert lines[1].startswith(f"{GAUGE_PRODUCT}: no measurable precipitation in the 24 hours")
    assert "unavailable" not in lines[1]


def test_radar_headline_when_gauge_estimate_is_missing() -> None:
    evidence = RainEvidence(
        rows={24: (Raster(24, 12, END), 6.8)},
        pass2=None,
        pass2_status="NOAA MRMS 24-hour Pass 2 data was unavailable.",
        radar_status="",
    )
    lines = describe_rain("Seattle", evidence, inches=True, time_zone="America/Los_Angeles")
    # Radar pixels are millimeters: 6.8 mm is about a quarter inch, not 6.80 inches.
    assert lines[1].startswith(f"{RADAR_PRODUCT}: about 0.27 inches")
    assert lines[-1].startswith("Source: NOAA radar estimates.")


def test_nothing_at_all_is_one_unavailable_line_with_a_reason() -> None:
    evidence = RainEvidence(
        rows={},
        pass2=None,
        pass2_status="NOAA MRMS 24-hour Pass 2 data was unavailable.",
        radar_status="The NOAA MRMS radar service could not be reached.",
    )
    lines = describe_rain("Tucson", evidence, inches=True)
    assert len(lines) == 2
    assert lines[1].startswith("Recent rain is unavailable. NOAA's precipitation estimates could not")


def test_nearest_window_and_metric_wording() -> None:
    other = END - timedelta(hours=5)
    evidence = RainEvidence(
        rows={},
        pass2=MultiSensorEstimate("item-1", other, 2.5),
        pass2_status="",
        radar_status="",
        requested_end=END,
    )
    lines = describe_rain("Denver", evidence, inches=False, time_zone="America/Denver")
    assert lines[1].startswith(f"{GAUGE_PRODUCT}, nearest 24-hour window: 2.5 millimeters")
    assert lines[1].endswith("not the requested ending.")
    assert format_rain_amount(0.005, inches=True) == "a trace, less than 0.01 inches"


def test_details_label_gauge_informed_values() -> None:
    evidence = RainEvidence(
        rows={},
        pass2=MultiSensorEstimate("item-9", END, 10.668),
        pass2_status="",
        radar_status="NOAA MRMS radar had no current 1-hour or 24-hour mosaic.",
    )
    lines = rain_details(ASHEVILLE, evidence, inches=True, time_zone="America/New_York")
    assert "Gauge-informed raw value: 10.668000 millimeters" in lines
    assert "Gauge-informed displayed value: 0.42 inches" in lines
    assert "Raster ID: item-9" in lines
    assert any(line.startswith("Radar-only 1-hour estimate: unavailable (NOAA MRMS") for line in lines)


def test_radar_mosaic_selection_and_pixel_validation() -> None:
    stamp = round(END.timestamp() * 1000)
    data = {
        "features": [
            {"attributes": {"name": "conus_QPE_01H", "objectid": 5, "idp_validendtime": stamp}},
            {"attributes": {"name": "conus_QPE_24H", "objectid": 6, "idp_validendtime": stamp}},
            {"attributes": {"name": "conus_QPE_24H", "objectid": 7, "idp_validendtime": stamp}},
            {"attributes": {"name": "other", "objectid": 8, "idp_validendtime": stamp}},
        ]
    }
    rasters = rasters_for_point(data, END + timedelta(minutes=30))
    assert set(rasters) == {1}  # two different 24-hour rasters for one time are ambiguous
    assert rasters_for_point(data, END + timedelta(hours=3)) == {}
    raster = rasters[1]
    good = {
        "value": "1.5",
        "catalogItems": {"features": [{"attributes": {"objectid": 5, "idp_validendtime": stamp}}]},
    }
    assert parse_pixel(good, raster) == 1.5
    assert parse_pixel({**good, "value": "-3"}, raster) is None
    assert parse_point_value({"values": [None]})[0] is None
    assert parse_point_value({"values": [2.0]}) == (2.0, "")


@needs_zones
def test_local_end_names_the_us_time_zone() -> None:
    assert recent_rain.local_end_phrase(END, "America/New_York") == (
        "7:00 AM Eastern time on December 27, 2026"
    )
    assert "Pacific time" in recent_rain.local_end_phrase(END, "America/Los_Angeles")


@needs_zones
def test_seven_am_window_uses_yesterday_until_published() -> None:
    early = datetime(2026, 12, 27, 13, 0, tzinfo=UTC)  # 8:00 AM Eastern
    assert window_end_utc(7, "America/New_York", early) == datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    later = datetime(2026, 12, 27, 15, 0, tzinfo=UTC)  # 10:00 AM Eastern
    assert window_end_utc(7, "America/New_York", later) == datetime(2026, 12, 27, 12, 0, tzinfo=UTC)


def test_outside_contiguous_us_sends_no_request(monkeypatch) -> None:
    def fail(*_args, **_kwargs):
        raise AssertionError("no request expected")

    monkeypatch.setattr("bt_weather.recent_rain.get_json", fail)
    oslo = WeatherLocation("2", "Oslo, Norway", 59.91, 10.75, country_code="NO")
    assert recent_rain.recent_rain_lines(oslo, inches=False) == [recent_rain.NOT_COVERED]


CSV = (
    "StationNumber,StationName,ObservationDate,ObservationTime,Latitude,Longitude,"
    "TotalPrecipAmt,NewSnowDepth,NewSnowSWE\n"
    "NC-BC-1,Asheville 1.2 N,2026-12-27,07:00 AM,35.61,-82.55,0.42,3.5,0.38\n"
    "NC-BC-2,Weaverville 2 S,2026-12-27,07:00 AM,35.68,-82.56,0.00,0,\n"
    "NC-BC-3,Black Mountain,2026-12-27,07:00 AM,35.61,-82.32,0.10,,\n"
    "NC-WK-9,Raleigh,2026-12-27,07:00 AM,35.78,-78.64,1.00,,\n"
    "SC-GR-1,Greenville,2026-12-27,07:00 AM,35.60,-82.56,0.50,,\n"
)


def test_cocorahs_gauges_give_liquid_equivalent_and_snowfall_separately() -> None:
    lines = nearby_gauge_lines(CSV, ASHEVILLE, state="NC", inches=True)
    assert len(lines) == 3
    assert lines[0].startswith("Asheville 1.2 N (NC-BC-1), 1.0 miles north.")
    assert "Total liquid-equivalent precipitation: 0.42 inches." in lines[0]
    assert "New snowfall depth: 3.5 inches. New snow water equivalent: 0.38 inches." in lines[0]
    assert "Observed December 27, 2026 at 7:00 AM station local time." in lines[0]
    weaverville = next(line for line in lines if "Weaverville" in line)
    assert "New snowfall depth: zero (observer reported no new snowfall)." in weaverville
    black_mountain = next(line for line in lines if "Black Mountain" in line)
    assert "New snowfall depth: not reported." in black_mountain
    assert not any("Raleigh" in line or "Greenville" in line for line in lines)


def test_cocorahs_report_names_its_source_and_state(monkeypatch) -> None:
    monkeypatch.setattr("bt_weather.recent_rain.get_bytes", lambda *_a, **_k: CSV.encode())
    lines = recent_rain.nearby_gauge_report(
        ASHEVILLE, inches=True, time_zone="America/New_York", today=NOW
    )
    assert lines[0] == GAUGE_HEADING
    assert lines[-1] == (
        "Source: CoCoRaHS, the Community Collaborative Rain, Hail and Snow Network "
        "(volunteer observers)."
    )

    def fail(*_a, **_k):
        raise HttpError("down")

    monkeypatch.setattr("bt_weather.recent_rain.get_bytes", fail)
    assert recent_rain.nearby_gauge_report(ASHEVILLE, inches=True, time_zone="")[1] == (
        "CoCoRaHS observations are temporarily unavailable."
    )
    assert state_code(ASHEVILLE) == "NC"
    assert state_code(WeatherLocation("3", "Tucson, AZ, US", 32.2, -110.9, "US")) == "AZ"
    assert state_code(WeatherLocation("4", "Paris, France", 48.8, 2.3, "FR")) == ""


def _feature(identifier: str, lon: float, lat: float, elevation: float | None) -> dict:
    props: dict = {"stationIdentifier": identifier, "name": f"{identifier} Airport"}
    if elevation is not None:
        props["elevation"] = {"unitCode": "wmoUnit:m", "value": elevation}
    return {"geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": props}


def test_station_choice_weighs_distance_and_elevation() -> None:
    listing = {
        "features": [
            _feature("KVAL", -82.60, 35.60, 300.0),  # first on the NWS list, far below
            _feature("KMTN", -82.70, 35.62, 1300.0),  # a little farther, similar height
        ]
    }
    stations = stations_from_json(listing, 35.5951, -82.5515)
    assert [station.identifier for station in stations] == ["KVAL", "KMTN"]
    fresh = (NOW - timedelta(minutes=20)).isoformat()
    reads: list[str] = []

    def read(station: Station) -> NwsReading:
        reads.append(station.identifier)
        return NwsReading(station=station.name, temperature_c=1.0, observed_at=fresh)

    chosen = select_reading(
        stations,
        1290.0,
        read,
        observed_at=lambda reading: reading.observed_at,
        has_temperature=lambda reading: reading.temperature_c is not None,
        now=NOW,
    )
    assert chosen is not None and chosen.station == "KMTN Airport"
    assert reads == ["KMTN"]  # a fresh best fit needs a single request


def test_old_first_reading_falls_back_to_a_fresh_one() -> None:
    stations = [Station("KA", "A", 1.0, None), Station("KB", "B", 5.0, None)]
    times = {
        "KA": (NOW - timedelta(hours=3)).isoformat(),
        "KB": (NOW - timedelta(minutes=10)).isoformat(),
    }
    chosen = select_reading(
        stations,
        None,
        lambda station: NwsReading(
            station=station.name, temperature_c=5.0, observed_at=times[station.identifier]
        ),
        observed_at=lambda reading: reading.observed_at,
        has_temperature=lambda reading: True,
        now=NOW,
    )
    assert chosen is not None and chosen.station == "B"


def test_source_line_names_station_distance_and_height() -> None:
    line = observation_source_line(
        station_id="KAVL",
        station_name="Asheville Regional Airport",
        observed_at=(NOW - timedelta(minutes=22)).isoformat(),
        distance_km=44.1,
        station_elevation_m=660.0,
        location_elevation_m=1950.0,
        metric=False,
        observed_when="December 27 at 2:08 PM",
        now=NOW,
    )
    assert line == (
        "Observed at Asheville Regional Airport (KAVL), December 27 at 2:08 PM "
        "(National Weather Service). About 27.4 miles from the selected location. "
        "Station elevation 2,165 feet. About 4,232 feet lower than the selected "
        "location's estimated terrain elevation (Open-Meteo)."
    )
    old = observation_source_line(
        station_id="KAVL",
        station_name="",
        observed_at=(NOW - timedelta(hours=2)).isoformat(),
        distance_km=0.05,
        station_elevation_m=None,
        location_elevation_m=None,
        metric=True,
        now=NOW,
    )
    assert old.startswith("Observed at station KAVL (National Weather Service).")
    assert "Less than 0.1 kilometers from the selected location." in old
    assert old.endswith("This is an older observation, not a fresh reading.")


def test_latest_station_reports_no_usable_observation(monkeypatch) -> None:
    def fake_get_json(url: str, **_kwargs):
        if "/points/" in url:
            return {"properties": {"observationStations": "https://api.weather.gov/x/stations"}}
        if url.endswith("/stations"):
            return {"features": [_feature("KAVL", -82.54, 35.43, 646.0)]}
        if "elevation" in url:
            return {"elevation": [650.0]}
        return {"properties": {}}

    monkeypatch.setattr("bt_weather.extras.get_json", fake_get_json)
    text = KeylessExtrasProvider().latest_station(ASHEVILLE)
    assert text == "Current conditions are temporarily unavailable: no usable station observation."


def test_latest_station_names_the_chosen_station(monkeypatch) -> None:
    observed = datetime.now(UTC).replace(microsecond=0).isoformat()

    def fake_get_json(url: str, **_kwargs):
        if "/points/" in url:
            return {"properties": {"observationStations": "https://api.weather.gov/x/stations"}}
        if url.endswith("/stations"):
            return {"features": [_feature("KAVL", -82.54, 35.43, 648.0)]}
        if "elevation" in url:
            return {"elevation": [650.0]}
        return {
            "properties": {
                "textDescription": "Cloudy",
                "temperature": {"unitCode": "wmoUnit:degC", "value": 5.0},
                "timestamp": observed,
            }
        }

    monkeypatch.setattr("bt_weather.extras.get_json", fake_get_json)
    text = KeylessExtrasProvider().latest_station(ASHEVILLE)
    assert text.startswith("Right now at KAVL Airport: 41 degrees Fahrenheit, cloudy")
    assert "(National Weather Service). About" in text
    assert "Near the selected location's estimated terrain elevation (Open-Meteo)." in text
    compact = station_text(NwsReading(station="X", temperature_c=0.0), compact=True)
    assert "Source:" not in compact


@pytest.mark.parametrize("metric", [False, True])
def test_fixture_provider_matches_the_new_signatures(metric: bool) -> None:
    fixture = FixtureExtrasProvider()
    location = WeatherLocation("f", "Tucson, Arizona, US", 32.2, -110.9, "US", "America/Phoenix")
    assert "(National Weather Service)" in fixture.latest_station(location, metric=metric)
    assert fixture.recent_rain(location, metric=metric)[1].startswith(GAUGE_PRODUCT)
    assert fixture.recent_rain_details(location, metric=metric, end_hour=7)


def _reading() -> NwsReading:
    return NwsReading(station="KAVL", temperature_c=5.0, wind_kmh=16.09344, gust_kmh=32.18688, wind_degrees=270.0)


def test_station_reading_follows_the_temperature_and_wind_settings() -> None:
    assert "41 degrees Fahrenheit" in station_text(_reading())
    assert "10 miles per hour" in station_text(_reading())
    text = station_text(_reading(), temperature_unit="C", wind_unit="km/h")
    assert "5 degrees Celsius" in text and "16 kilometers per hour" in text
    assert "Fahrenheit" not in text and "miles per hour" not in text
    compact = station_text(_reading(), compact=True, temperature_unit="C", wind_unit="m/s")
    assert "Temperature: 5 degrees Celsius" in compact
    assert "4 meters per second" in compact
    assert "Gust: 9 meters per second" in compact
    assert "9 knots" in station_text(_reading(), wind_unit="kts")
