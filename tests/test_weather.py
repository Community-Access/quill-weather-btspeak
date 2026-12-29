from __future__ import annotations

import json
import tempfile
import wave
from datetime import date
from pathlib import Path

import pytest

from bt_weather import __version__, date_query
from bt_weather.alert_browser import AlertBrowser, filtered_alerts, hazard_digest
from bt_weather.alert_sound import ensure_sound
from bt_weather.alert_sources import parse_canadian_alerts
from bt_weather.extras import (
    AroundSample,
    NwsReading,
    PollenLevels,
    around_text,
    clean_product_text,
    marine_text,
    outlook_at,
    parse_pollen,
    station_text,
)
from bt_weather.fixtures import FixtureHistoryProvider, FixtureWeatherProvider
from bt_weather.history import parse_past_day
from bt_weather.history_render import past_day_lines, range_lines, same_date_lines
from bt_weather.http import HttpError, HttpResponseTooLarge, get_json
from bt_weather.models import (
    AlertStatus,
    ReportStatus,
    WeatherAlert,
    WeatherLocation,
)
from bt_weather.place_catalog import country_choices, locations_for_country
from bt_weather.providers import (
    OpenMeteoNwsProvider,
    parse_air_quality,
    parse_alerts,
    parse_forecast,
    parse_nominatim_locations,
)
from bt_weather.release_notes import RELEASE_NOTES, release_note_lines, release_versions
from bt_weather.render import (
    alert_summary_lines,
    current_report_lines,
    daily_lines,
    hourly_lines,
    source_lines,
)
from bt_weather.service import WeatherService
from bt_weather.storage import WeatherSettings, WeatherStore

LOCATION = WeatherLocation(
    identifier="test",
    name="Tucson, Arizona, US",
    latitude=32.2226,
    longitude=-110.9747,
    country_code="US",
    timezone="America/Phoenix",
)


def test_fixture_report_contains_alerts_before_conditions() -> None:
    report = FixtureWeatherProvider().refresh(LOCATION)
    lines = current_report_lines(report, WeatherStore(Path(".")).load_settings())

    assert "1 active weather alert." in lines
    assert any("Severe Thunderstorm Warning" in line for line in lines)
    assert lines.index("1 active weather alert.") < next(
        index for index, line in enumerate(lines) if line.startswith("Right now it is")
    )


def test_no_alerts_is_distinct_from_unavailable() -> None:
    report = FixtureWeatherProvider().refresh(LOCATION)
    report.alerts = []
    report.alert_evidence.status = AlertStatus.CURRENT
    assert alert_summary_lines(report) == ["No active weather alerts."]

    report.alert_evidence.status = AlertStatus.UNAVAILABLE
    report.alert_evidence.note = "The source timed out."
    assert alert_summary_lines(report)[0] == "Weather alerts could not be checked."


def test_report_round_trip_preserves_evidence() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        store = WeatherStore(Path(temporary))
        report = FixtureWeatherProvider().refresh(LOCATION)
        store.save_report(report)
        restored = store.load_report()

    assert restored is not None
    assert restored.location == report.location
    assert restored.alerts[0].event == "Severe Thunderstorm Warning"
    assert restored.report_evidence.status == ReportStatus.CURRENT
    assert restored.alert_evidence.status == AlertStatus.CURRENT


def test_new_locations_keep_the_first_default_until_the_user_changes_it() -> None:
    second_location = WeatherLocation(
        identifier="second",
        name="Phoenix, Arizona, US",
        latitude=33.4484,
        longitude=-112.0740,
        country_code="US",
        timezone="America/Phoenix",
    )
    third_location = WeatherLocation(
        identifier="third",
        name="Denver, Colorado, US",
        latitude=39.7392,
        longitude=-104.9903,
        country_code="US",
        timezone="America/Denver",
    )
    with tempfile.TemporaryDirectory() as temporary:
        service = WeatherService(WeatherStore(Path(temporary)), FixtureWeatherProvider())
        first = service.add_location(LOCATION)
        second = service.add_location(second_location)

        assert service.primary_id == first.identifier
        assert service.set_primary(second.identifier)

        service.add_location(third_location)
        assert service.primary_id == second.identifier


def test_locations_deduplicate_coordinates_and_zone_codes_separately(tmp_path) -> None:
    service = WeatherService(WeatherStore(tmp_path), FixtureWeatherProvider())
    point = service.add_location(LOCATION)
    same_point = service.add_location(
        WeatherLocation(
            identifier="point-copy",
            name="Another Tucson label",
            latitude=LOCATION.latitude + 0.000001,
            longitude=LOCATION.longitude,
            country_code="US",
        )
    )
    zone = service.add_location(
        WeatherLocation(
            identifier="zone",
            name="Pima County",
            latitude=LOCATION.latitude,
            longitude=LOCATION.longitude,
            country_code="US",
            zone_id="MDC019",
        )
    )
    same_zone = service.add_location(
        WeatherLocation(
            identifier="zone-copy",
            name="Pima County again",
            latitude=31.0,
            longitude=-112.0,
            country_code="US",
            zone_id="mdc019",
        )
    )

    assert same_point.identifier == point.identifier
    assert same_zone.identifier == zone.identifier
    assert zone.identifier != point.identifier
    restored = WeatherService(WeatherStore(tmp_path), FixtureWeatherProvider())
    assert restored.locations[1].zone_id == "MDC019"


def test_bundled_country_city_catalog_is_sorted_and_offline() -> None:
    countries = country_choices()
    places = locations_for_country("us")
    portlands = [place.name for place in places if place.name.startswith("Portland")]

    assert countries["US"] == "United States"
    assert len(countries) >= 40
    assert len(places) >= 50
    assert portlands == [
        "Portland, Maine, United States",
        "Portland, Oregon, United States",
    ]


def test_seen_release_version_is_persisted_separately() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        store = WeatherStore(Path(temporary))
        assert store.load_seen_release_version() == ""

        store.save_seen_release_version(__version__)

        restored = WeatherStore(Path(temporary))
        assert restored.load_seen_release_version() == __version__
        assert restored.settings_path.exists() is False


def test_current_version_is_in_the_release_history() -> None:
    assert __version__ in RELEASE_NOTES
    assert release_note_lines("0.1")[0] == "Quill Weather 0.1"
    initial_notes = "\n".join(release_note_lines("0.1")).casefold()
    previous_notes = "\n".join(release_note_lines("0.2")).casefold()
    current_notes = "\n".join(release_note_lines("1.0")).casefold()
    patch_notes = "\n".join(release_note_lines("1.0.1")).casefold()
    units_notes = "\n".join(release_note_lines(__version__)).casefold()
    assert __version__ == "1.0.2"
    assert release_versions()[0] == __version__
    assert "latest station reading" in units_notes and "celsius" in units_notes
    assert "recent rain" in patch_notes
    assert "gauge-informed noaa mrms estimate" in patch_notes
    assert "liquid-equivalent precipitation" in patch_notes
    assert "latest station reading" in patch_notes
    assert "combined all locations report" in initial_notes
    assert "dots 3-5-6" not in initial_notes
    assert "dots 3-5-6" in previous_notes
    assert "browse active alerts" in current_notes
    assert "hazard category, event, and text" in current_notes
    assert "search worldwide" in current_notes
    assert "choose compact reports" in current_notes
    assert "without changing which location is the default" in current_notes


def test_provider_failure_uses_explicit_stale_cache() -> None:
    class FailingProvider:
        def search_locations(self, query: str):
            raise AssertionError("not used")

        def refresh(self, location):
            raise HttpError("The provider timed out.")

    with tempfile.TemporaryDirectory() as temporary:
        store = WeatherStore(Path(temporary))
        fresh = FixtureWeatherProvider().refresh(LOCATION)
        store.save_report(fresh)
        service = WeatherService(store, FailingProvider())
        service.locations = [LOCATION]
        service.primary_id = LOCATION.identifier
        result = service.refresh(LOCATION)

    assert result.report_evidence.status == ReportStatus.STALE
    assert result.alert_evidence.status == AlertStatus.STALE
    assert any("stale" in line.lower() for line in source_lines(result))


def test_open_meteo_parse_is_tolerant_of_missing_optional_values() -> None:
    raw = {
        "current": {
            "temperature_2m": 70,
            "weather_code": 2,
            "time": "2026-12-10T12:00",
        },
        "hourly": {
            "time": ["2026-12-10T13:00"],
            "temperature_2m": [72],
            "precipitation_probability": [20],
            "weather_code": [61],
        },
        "daily": {
            "time": ["2026-12-10"],
            "temperature_2m_max": [75],
            "temperature_2m_min": [50],
            "precipitation_probability_max": [30],
            "weather_code": [3],
        },
    }
    report = parse_forecast(LOCATION, raw)
    assert report.current is not None
    assert report.current.temperature_f == 70
    assert report.hourly[0].condition == "light rain"
    assert report.daily[0].condition == "overcast"


def test_nws_alert_parser_rejects_malformed_shape() -> None:
    with pytest.raises(HttpError):
        parse_alerts({"features": {}})


def test_location_search_retries_a_simpler_city_name(monkeypatch) -> None:
    queries: list[str] = []

    def fake_get_json(url: str, **_kwargs):
        if "nominatim.openstreetmap.org" in url:
            return []
        from urllib.parse import parse_qs, urlparse

        query = parse_qs(urlparse(url).query)["name"][0]
        queries.append(query)
        if query == "Tucson":
            return {
                "results": [
                    {
                        "name": "Tucson",
                        "admin1": "Arizona",
                        "country_code": "US",
                        "latitude": 32.2,
                        "longitude": -110.9,
                        "timezone": "America/Phoenix",
                    }
                ]
            }
        return {"generationtime_ms": 0.1}

    monkeypatch.setattr("bt_weather.providers.get_json", fake_get_json)
    result = OpenMeteoNwsProvider().search_locations("Tucson Arizona")

    assert queries == ["Tucson Arizona", "Tucson"]
    assert result.locations[0].name == "Tucson, Arizona, US"


def test_zip_search_falls_back_when_geocoding_fails(monkeypatch) -> None:
    calls: list[str] = []

    def fake_get_json(url: str, **_kwargs):
        calls.append(url)
        if "nominatim.openstreetmap.org" in url:
            raise HttpError("The provider timed out.")
        assert url == "https://api.zippopotam.us/us/85701"
        return {
            "places": [
                {
                    "place name": "Tucson",
                    "state abbreviation": "AZ",
                    "latitude": "32.22",
                    "longitude": "-110.97",
                }
            ]
        }

    monkeypatch.setattr("bt_weather.providers.get_json", fake_get_json)
    result = OpenMeteoNwsProvider().search_locations("85701")

    assert len(calls) == 2
    assert result.locations[0].name == "Tucson, AZ, US"
    assert result.locations[0].country_code == "US"
    assert result.attribution == "Zippopotam.us"


def test_zip_no_match_still_tries_open_meteo(monkeypatch) -> None:
    calls: list[str] = []

    def fake_get_json(url: str, **_kwargs):
        calls.append(url)
        if "nominatim.openstreetmap.org" in url:
            return []
        if "api.zippopotam.us" in url:
            raise HttpError("The provider returned HTTP 404.", status=404)
        return {
            "results": [
                {
                    "name": "Example",
                    "country_code": "US",
                    "latitude": 33.0,
                    "longitude": -112.0,
                }
            ]
        }

    monkeypatch.setattr("bt_weather.providers.get_json", fake_get_json)
    result = OpenMeteoNwsProvider().search_locations("99999")

    assert len(calls) == 3
    assert result.locations[0].name == "Example, US"


def test_international_numeric_postal_search_falls_back_to_open_meteo(monkeypatch) -> None:
    calls: list[str] = []

    def fake_get_json(url: str, **_kwargs):
        calls.append(url)
        if "nominatim.openstreetmap.org" in url:
            return []
        from urllib.parse import parse_qs, urlparse

        assert parse_qs(urlparse(url).query)["name"] == ["1234"]
        return {
            "results": [
                {
                    "name": "Sampleville",
                    "country_code": "DE",
                    "latitude": 51.0,
                    "longitude": 9.0,
                }
            ]
        }

    monkeypatch.setattr("bt_weather.providers.get_json", fake_get_json)
    result = OpenMeteoNwsProvider().search_locations("1234")

    assert len(calls) == 2
    assert result.locations[0].name == "Sampleville, DE"
    assert result.attribution == "Open-Meteo geocoding"


def test_nominatim_results_are_attributed_and_persistently_cached(
    monkeypatch,
    tmp_path,
) -> None:
    calls: list[str] = []

    def fake_get_json(url: str, **_kwargs):
        calls.append(url)
        return [
            {
                "lat": "48.8566",
                "lon": "2.3522",
                "name": "Paris",
                "addresstype": "city",
                "address": {
                    "city": "Paris",
                    "state": "Ile-de-France",
                    "country": "France",
                    "country_code": "fr",
                },
            }
        ]

    monkeypatch.setattr("bt_weather.providers.get_json", fake_get_json)
    cache_path = tmp_path / "weather-geocoding-cache.json"
    first = OpenMeteoNwsProvider(cache_path).search_locations("Paris")
    second = OpenMeteoNwsProvider(cache_path).search_locations("paris")

    assert len(calls) == 1
    assert first.locations[0].name == "Paris, Ile-de-France, France"
    assert first.attribution == "© OpenStreetMap contributors"
    assert second.locations[0] == first.locations[0]
    assert cache_path.exists()


def test_nominatim_postal_search_discards_non_postcode_number_matches() -> None:
    results = parse_nominatim_locations(
        [
            {
                "lat": "32.2",
                "lon": "-110.9",
                "name": "85701 Road",
                "type": "road",
                "address": {
                    "road": "85701 Road",
                    "city": "Tucson",
                    "country": "United States",
                    "country_code": "us",
                },
            },
            {
                "lat": "32.22",
                "lon": "-110.97",
                "name": "85701",
                "addresstype": "postcode",
                "address": {
                    "postcode": "85701",
                    "city": "Tucson",
                    "state": "Arizona",
                    "country": "United States",
                    "country_code": "us",
                },
            },
        ],
        "85701",
    )

    assert len(results) == 1
    assert results[0].name == "85701 - 85701, Arizona, United States"


def test_nws_zone_code_search_resolves_name_and_center(monkeypatch) -> None:
    calls: list[str] = []

    def fake_get_json(url: str):
        calls.append(url)
        return {
            "properties": {"name": "Pima County", "state": "AZ"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [-112.0, 31.0],
                    [-110.0, 31.0],
                    [-110.0, 33.0],
                    [-112.0, 33.0],
                    [-112.0, 31.0],
                ]],
            },
        }

    monkeypatch.setattr("bt_weather.providers.get_json", fake_get_json)
    result = OpenMeteoNwsProvider().search_locations("mdz013")

    assert calls == ["https://api.weather.gov/zones/forecast/MDZ013"]
    location = result.locations[0]
    assert location.name == "Pima County, AZ (forecast zone MDZ013)"
    assert location.latitude == 32
    assert location.longitude == -111
    assert location.zone_id == "MDZ013"


def test_alert_sound_is_valid_mono_wav_and_honors_repeat_count() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        path, duration = ensure_sound(Path(temporary), 2)
        with wave.open(str(path), "rb") as source:
            assert source.getnchannels() == 1
            assert source.getsampwidth() == 2
            assert source.getframerate() == 22_050
            assert source.getnframes() > 42_000
    assert duration == pytest.approx(1.95)


def test_notified_alert_ids_survive_service_restart() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        store = WeatherStore(Path(temporary))
        first = WeatherService(store, FixtureWeatherProvider())
        report = FixtureWeatherProvider().refresh(LOCATION)
        fresh = first.unnotified_alerts(report.alerts)
        assert fresh == report.alerts
        first.mark_alerts_notified(fresh)

        second = WeatherService(store, FixtureWeatherProvider())
        assert second.unnotified_alerts(report.alerts) == []


def test_alert_sound_settings_are_normalized_and_persisted() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        store = WeatherStore(Path(temporary))
        settings = WeatherSettings(
            alert_sound_enabled=False,
            alert_sound_repeats=99,
        )
        store.save_settings(settings)
        restored = store.load_settings()
    assert restored.alert_sound_enabled is False
    assert restored.alert_sound_repeats == 5


def test_date_history_understands_natural_dates_and_rejects_future() -> None:
    today = date(2026, 12, 10)
    assert date_query.parse("yesterday", today=today).start == date(2026, 12, 9)
    assert date_query.parse("March 14 2011", today=today).start == date(2011, 3, 14)
    with pytest.raises(date_query.DateQueryError):
        date_query.check(date(2027, 1, 1), today=today)


def test_history_parser_and_rendering_keep_metric_data() -> None:
    raw = {
        "daily": {
            "time": ["2025-12-10"],
            "weather_code": [3],
            "temperature_2m_max": [18.2],
            "temperature_2m_min": [4.4],
            "precipitation_sum": [6.5],
            "snowfall_sum": [0],
            "wind_speed_10m_max": [24],
            "sunrise": ["2025-12-10T07:10"],
            "sunset": ["2025-12-10T17:20"],
        },
        "hourly": {
            "time": ["2025-12-10T15:00"],
            "temperature_2m": [17],
            "apparent_temperature": [16],
            "precipitation": [0.2],
            "snowfall": [0],
            "weather_code": [61],
            "wind_speed_10m": [18],
            "wind_direction_10m": [240],
            "relative_humidity_2m": [45],
        },
    }
    day = parse_past_day(raw, "2025-12-10", "archive")
    assert day is not None
    assert day.condition == "overcast"
    assert day.hours[0].condition == "light rain"
    lines = past_day_lines(day, "Tucson", "F")
    assert any("High 65 degrees Fahrenheit" in line for line in lines)
    assert any("3:00 PM" in line for line in lines)


def test_same_date_and_range_history_summaries() -> None:
    provider = FixtureHistoryProvider()
    result = provider.same_date(
        LOCATION,
        12,
        10,
        5,
        today=date(2026, 12, 10),
    )
    lines = same_date_lines(result, 12, 10, "F")
    assert any("Across 5 years" in line for line in lines)
    assert any("warmest high" in line for line in lines)

    ranged = provider.date_range(
        LOCATION,
        date(2026, 12, 8),
        date(2026, 12, 10),
    )
    text = "\n".join(range_lines(ranged, "F"))
    assert "3 days found" in text
    assert "Total precipitation" in text


def test_air_quality_parser_has_category() -> None:
    result = parse_air_quality(
        {"current": {"us_aqi": 62, "pm2_5": 12.4}}
    )
    assert result is not None
    assert result.category == "Moderate"
    assert result.pm2_5 == 12.4


def test_weather_around_renders_wet_directions_without_surplus_claims() -> None:
    lines = around_text(
        [
            AroundSample(None, 0),
            AroundSample(
                45,
                40,
                precipitation=2,
                weather_code=61,
                wind_kmh=20,
                wind_from=45,
            ),
        ],
        metric=False,
    )
    assert lines[0] == "Dry here now."
    assert any("Rain 25 miles northeast" in line for line in lines)
    assert any("moving toward you" in line for line in lines)


def test_weather_around_reports_incomplete_coverage_in_both_styles() -> None:
    samples = [AroundSample(None, 0), AroundSample(45, 40)]

    sentences = around_text(samples, metric=False, expected_points=17)
    compact = around_text(
        samples,
        metric=False,
        compact=True,
        expected_points=17,
    )

    assert any("could not be fully checked" in line for line in sentences)
    assert not any("No rain or snow within" in line for line in sentences)
    assert any("incomplete coverage" in line for line in compact)


def test_station_report_states_when_wind_is_missing() -> None:
    reading = NwsReading(
        station="Tucson International Airport",
        temperature_c=25,
        description="Clear",
    )

    assert "wind not reported" in station_text(reading)
    assert "Wind: not reported" in station_text(reading, compact=True)


def test_pollen_and_marine_parsers_are_tolerant() -> None:
    assert parse_pollen({"current": {"grass_pollen": 28}}) == PollenLevels(
        {"grass": 28}
    )
    text = marine_text(
        type("Marine", (), {
            "wave_height_m": 0.6,
            "wave_direction": 270.0,
            "wave_period_s": 8.0,
            "swell_height_m": 0.3,
            "sea_temperature_c": 18.0,
        })(),
        metric=False,
    )
    assert "waves 2 feet from the west" in text
    assert "sea temperature 64 degrees" in text


def test_canadian_alert_parser_keeps_only_containing_alert() -> None:
    containing = {
        "type": "Polygon",
        "coordinates": [
            [[-111.1, 32.1], [-110.8, 32.1], [-110.8, 32.4], [-111.1, 32.4], [-111.1, 32.1]]
        ],
    }
    raw = {
        "features": [
            {
                "id": "one",
                "geometry": containing,
                "properties": {
                    "alert_name_en": "FROST WARNING",
                    "alert_type": "warning",
                    "risk_colour_en": "yellow",
                    "alert_text_en": "Frost is expected.",
                    "feature_name_en": "Test Region",
                    "province": "AB",
                },
            }
        ]
    }
    alerts = parse_canadian_alerts(raw, 32.22, -110.97)
    assert alerts[0].event == "Frost Warning"
    assert alerts[0].severity == "Moderate"
    assert alerts[0].source == "Environment and Climate Change Canada"


def test_spc_outlook_and_nws_text_cleanup() -> None:
    raw = {
        "features": [
            {
                "properties": {"LABEL": "MRGL"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[-112, 31], [-109, 31], [-109, 34], [-112, 34], [-112, 31]]
                    ],
                },
            }
        ]
    }
    assert outlook_at(raw, 32.2, -110.9) == ("MRGL", 1)
    cleaned = clean_product_text(
        "AFDXYZ\n\n.DISCUSSION...Short text. More text.\n&&\n"
    )
    assert "&&" not in cleaned
    assert "Discussion." in cleaned


def test_coordinate_search_accepts_valid_latitude_and_longitude() -> None:
    result = OpenMeteoNwsProvider().search_locations("32.22, -110.97")

    assert result.error == ""
    assert len(result.locations) == 1
    assert result.locations[0].latitude == pytest.approx(32.22)
    assert result.locations[0].longitude == pytest.approx(-110.97)

    invalid = OpenMeteoNwsProvider().search_locations("92, 0")
    assert "within the world" in invalid.error


def test_alert_browser_zone_query_and_generic_stale_result_keep_check_time(
    monkeypatch,
    tmp_path,
) -> None:
    browser = AlertBrowser(tmp_path)
    zone = WeatherLocation(
        identifier="zone",
        name="Pima County",
        latitude=32,
        longitude=-111,
        country_code="US",
        zone_id="MDZ013",
    )
    calls: list[str] = []

    def get_json(url: str):
        calls.append(url)
        return {"features": []}

    monkeypatch.setattr("bt_weather.alert_browser.get_json", get_json)
    first = browser.for_location(zone)
    assert "zone=MDZ013" in calls[0]

    def fail(_url: str):
        raise HttpError("The provider timed out.")

    monkeypatch.setattr("bt_weather.alert_browser.get_json", fail)
    stale = browser.for_location(zone)

    assert stale.status == "stale"
    assert stale.stale
    assert stale.checked_at == first.checked_at
    assert "showing results checked at" in stale.note


def test_saved_location_reordering_preserves_primary_and_persists() -> None:
    second = WeatherLocation("second", "Phoenix", 33.4, -112.0)
    third = WeatherLocation("third", "Denver", 39.7, -104.9)
    with tempfile.TemporaryDirectory() as temporary:
        store = WeatherStore(Path(temporary))
        service = WeatherService(store, FixtureWeatherProvider())
        first = service.add_location(LOCATION)
        saved_second = service.add_location(second)
        service.add_location(third)
        service.set_primary(saved_second.identifier)

        assert service.move_location(saved_second.identifier, 1)
        assert [item.identifier for item in service.locations] == [
            first.identifier,
            "loc-3",
            saved_second.identifier,
        ]
        assert service.primary_id == saved_second.identifier
        assert not service.move_location(saved_second.identifier, 1)

        restored = WeatherService(store, FixtureWeatherProvider())
        assert [item.identifier for item in restored.locations] == [
            first.identifier,
            "loc-3",
            saved_second.identifier,
        ]
        assert restored.primary_id == saved_second.identifier


def test_compact_current_and_hourly_reports_use_short_labeled_lines() -> None:
    settings = WeatherSettings(report_style="compact")
    report = FixtureWeatherProvider().refresh(LOCATION)

    current = current_report_lines(report, settings)
    hourly = hourly_lines(report, settings)
    daily = daily_lines(report, settings)

    assert "Temperature: 76 degrees Fahrenheit" in current
    assert "Humidity: 32 percent" in current
    assert "Right now it is 76 degrees Fahrenheit and partly cloudy." not in current
    assert "Temperature: 78 degrees Fahrenheit" in hourly
    assert "Precipitation chance: 15 percent" in hourly
    assert not any(line.endswith("partly cloudy.") for line in hourly)
    assert any(line.startswith("High: ") for line in daily)
    assert any(line.startswith("Low: ") for line in daily)


def test_compact_history_uses_one_labeled_value_per_line() -> None:
    provider = FixtureHistoryProvider()
    day = provider.past_day(LOCATION, date(2025, 12, 10))
    same = provider.same_date(
        LOCATION,
        12,
        10,
        5,
        today=date(2026, 12, 10),
    )

    day_lines = past_day_lines(day, "Tucson", "F", report_style="compact")
    same_lines = same_date_lines(same, 12, 10, "F", "compact")

    assert "High: 79 degrees Fahrenheit" in day_lines
    assert "Low: 54 degrees Fahrenheit" in day_lines
    assert any(line.startswith("Temperature: ") for line in day_lines)
    assert "Years with data: 5" in same_lines
    assert any(line.startswith("Average high: ") for line in same_lines)


def test_nws_alert_browser_follows_only_same_host_pages(monkeypatch, tmp_path) -> None:
    calls = []

    def get_json(url):
        calls.append(url)
        if "cursor=next" in url:
            return {"features": []}
        return {
            "features": [
                {
                    "id": "https://api.weather.gov/alerts/a",
                    "properties": {
                        "event": "Flood Warning",
                        "severity": "Severe",
                        "headline": "Flooding expected.",
                        "instruction": "Move to higher ground.",
                        "areaDesc": "Pima County",
                        "expires": "2999-01-01T00:00:00Z",
                    },
                }
            ],
            "pagination": {
                "next": "https://example.org/alerts?cursor=next",
            },
        }

    monkeypatch.setattr("bt_weather.alert_browser.get_json", get_json)
    result = AlertBrowser(tmp_path).browse("state", "az")

    assert len(calls) == 1
    assert result.status == "partial"
    assert "Some alert pages" in result.note
    assert result.alerts[0].instruction == "Move to higher ground."


def test_oversized_http_response_remains_a_bounded_failure(monkeypatch) -> None:
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, size):
            assert size == 2_000_001
            return b"x" * size

    monkeypatch.setattr("bt_weather.http.urllib.request.urlopen", lambda *_args, **_kwargs: Response())
    with pytest.raises(HttpResponseTooLarge, match="response is too large"):
        get_json("https://api.weather.gov/alerts/active")


def test_nationwide_alerts_split_oversized_results_and_deduplicate(monkeypatch, tmp_path) -> None:
    from urllib.parse import parse_qs, urlsplit

    calls = []

    def get_json(url):
        query = parse_qs(urlsplit(url).query)
        calls.append(query)
        severity = query.get("severity", [""])[0]
        region = query.get("region_type", [""])[0]
        if not severity or (severity == "Moderate" and not region):
            raise HttpResponseTooLarge()
        identifier = "shared" if severity == "Moderate" else severity
        return {
            "features": [{
                "id": identifier,
                "properties": {
                    "event": "Flood Warning",
                    "severity": severity.title(),
                    "expires": "2999-01-01T00:00:00Z",
                },
            }]
        }

    monkeypatch.setattr("bt_weather.alert_browser.get_json", get_json)
    result = AlertBrowser(tmp_path).browse("nws")

    assert result.status == "current"
    assert len(result.alerts) == 5
    assert [alert.identifier for alert in result.alerts].count("shared") == 1
    assert {q.get("region_type", [""])[0] for q in calls} == {"", "land", "marine"}
    assert {q.get("severity", [""])[0] for q in calls} == {
        "", "Extreme", "Severe", "Moderate", "Minor", "Unknown",
    }


def test_nationwide_partition_failure_does_not_claim_complete_results(monkeypatch, tmp_path) -> None:
    from urllib.parse import parse_qs, urlsplit

    def get_json(url):
        query = parse_qs(urlsplit(url).query)
        if "severity" not in query:
            raise HttpResponseTooLarge()
        if query["severity"] == ["Severe"]:
            raise HttpError("The provider timed out.")
        return {"features": []}

    monkeypatch.setattr("bt_weather.alert_browser.get_json", get_json)
    with pytest.raises(HttpError, match="timed out"):
        AlertBrowser(tmp_path).browse("nws")


def test_nationwide_unsplittable_response_explains_fallback(monkeypatch, tmp_path) -> None:
    def get_json(_url):
        raise HttpResponseTooLarge()

    monkeypatch.setattr("bt_weather.alert_browser.get_json", get_json)
    with pytest.raises(HttpError, match="Choose a U.S. state or territory"):
        AlertBrowser(tmp_path).browse("nws")


def test_nationwide_partition_limit_is_labeled_partial(monkeypatch, tmp_path) -> None:
    from urllib.parse import parse_qs, urlsplit

    def get_json(url):
        query = parse_qs(urlsplit(url).query)
        if "severity" not in query:
            raise HttpResponseTooLarge()
        severity = query["severity"][0]
        return {"features": [{
            "id": severity,
            "properties": {"event": "Flood Warning", "expires": "2999-01-01T00:00:00Z"},
        }]}

    monkeypatch.setattr("bt_weather.alert_browser.get_json", get_json)
    monkeypatch.setattr("bt_weather.alert_browser._MAX_ALERTS", 2)
    result = AlertBrowser(tmp_path).browse("nws")

    assert result.status == "partial"
    assert len(result.alerts) == 2
    assert "limited" in result.note


def test_canadian_regional_browser_includes_unlocated_polygon_alerts(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(
        "bt_weather.alert_browser.get_json",
        lambda _url: {
            "features": [
                {
                    "id": "canada-1",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[-76, 45], [-75, 45], [-75, 46], [-76, 45]]],
                    },
                    "properties": {
                        "alert_name_en": "Snowfall Warning",
                        "alert_text_en": "Heavy snow is expected.",
                        "province": "Ontario",
                    },
                }
            ]
        },
    )

    result = AlertBrowser(tmp_path).browse("canada")

    assert result.status == "current"
    assert result.alerts[0].event == "Snowfall Warning"
    assert result.alerts[0].description == "Heavy snow is expected."


def test_norway_feed_preserves_alert_severity_and_location(monkeypatch, tmp_path) -> None:
    feed = b"""<rss><channel><item>
      <guid>norway-warning-1</guid><title>Flood, warning</title>
      <link>https://api.met.no/weatherapi/metalerts/2.0/current/warning-1.xml</link>
      <event>Flood</event><severity>Severe</severity><urgency>Immediate</urgency>
      <areaDesc>Oslo</areaDesc><expires>2999-01-01T00:00:00Z</expires>
    </item></channel></rss>"""
    monkeypatch.setattr("bt_weather.alert_browser.get_bytes", lambda *_args, **_kwargs: feed)

    result = AlertBrowser(tmp_path).browse("norway")

    assert result.source == "MET Norway"
    assert result.alerts[0].event == "Flood"
    assert result.alerts[0].severity == "Severe"
    assert result.alerts[0].urgency == "Immediate"
    assert result.alerts[0].area == "Oslo"
    assert result.alerts[0].expires == "2999-01-01T00:00:00Z"


def test_meteoalarm_country_feed_defers_full_text_and_adds_required_notice(
    monkeypatch,
    tmp_path,
) -> None:
    feed = b"""<feed xmlns="http://www.w3.org/2005/Atom">
    <entry>
      <id>warning-1</id><title>Rain warning</title><updated>2026-12-10T12:00:00Z</updated>
      <severity>Moderate</severity><urgency>Expected</urgency><areaDesc>Tyrol</areaDesc>
      <link type="application/cap+xml"
        href="https://feeds.meteoalarm.org/api/v1/warnings/warning-1"/>
      <geocode><valueName>EMMA_ID</valueName><value>AT001</value></geocode>
    </entry></feed>"""
    cap = b"""<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
    <identifier>cap-1</identifier><sent>2026-12-10T12:00:00Z</sent>
    <info><senderName>GeoSphere Austria</senderName><language>en-GB</language>
      <event>Rain</event><severity>Moderate</severity><urgency>Expected</urgency>
      <headline>Heavy rain expected.</headline><description>Official warning text.</description>
      <instruction>Take care.</instruction><expires>2999-01-01T00:00:00Z</expires>
      <area><areaDesc>Tyrol</areaDesc></area>
    </info></alert>"""
    calls = []

    def get_bytes(url, **_kwargs):
        calls.append(url)
        return feed if "feeds/meteoalarm" in url else cap

    monkeypatch.setattr("bt_weather.alert_browser.get_bytes", get_bytes)
    browser = AlertBrowser(tmp_path)
    result = browser.browse("country", "AT")
    detail = browser.detail(result, result.alerts[0])

    assert result.source == "MeteoAlarm"
    assert "country-wide" in result.note
    assert result.alerts[0].severity == "Moderate"
    assert [item.identifier for item in filtered_alerts(result.alerts, severity="Moderate")] == [
        result.alerts[0].identifier
    ]
    assert detail.event == "Rain"
    assert detail.source == "GeoSphere Austria"
    assert detail.instruction == "Take care."
    assert "www.meteoalarm.org" in detail.description
    assert calls == [
        "https://feeds.meteoalarm.org/feeds/meteoalarm-legacy-atom-austria",
        "https://feeds.meteoalarm.org/api/v1/warnings/warning-1",
    ]
    assert browser.detail(result, result.alerts[0]).description == detail.description
    assert len(calls) == 2


def test_meteoalarm_stale_cache_is_labeled_when_refresh_fails(
    monkeypatch,
    tmp_path,
) -> None:
    cache_path = tmp_path / "weather-alert-browser-cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "meteoalarm:AT": {
                    "checked_at": "2020-01-01T00:00:00+00:00",
                    "rows": [
                        {
                            "identifier": "cached-warning",
                            "title": "Rain warning",
                            "status": "Actual",
                            "message_type": "Alert",
                            "expires": "2999-01-01T00:00:00+00:00",
                        }
                    ],
                }
            }
        ),
        encoding="utf-8",
    )
    def fail_refresh(*_args, **_kwargs):
        raise HttpError("Provider timed out.")

    monkeypatch.setattr("bt_weather.alert_browser.get_bytes", fail_refresh)

    result = AlertBrowser(tmp_path).browse("country", "AT")

    assert result.status == "stale"
    assert result.checked_at == "2020-01-01T00:00:00+00:00"
    assert result.alerts[0].identifier == "cached-warning"
    assert "stale cached alert feed" in result.note
    assert "country-wide" in result.note


def test_alert_browser_filters_do_not_change_watch_filters() -> None:
    alerts = [
        WeatherAlert("a", "Flood Warning", severity="Severe", area="Pima County"),
        WeatherAlert("b", "Wind Advisory", severity="Minor", area="Pinal County"),
    ]
    settings = WeatherSettings(severity_floor="all", muted_alert_events=["wind"])

    selected = filtered_alerts(alerts, text="pima flood", severity="Severe")

    assert [alert.identifier for alert in selected] == ["a"]
    assert settings.severity_floor == "all"
    assert settings.muted_alert_events == ["wind"]


def test_alert_browser_supports_category_event_text_and_hazard_digest() -> None:
    alerts = [
        WeatherAlert(
            "flood-1",
            "Flood Warning",
            severity="Severe",
            headline="Flooding expected.",
            description="Pima County creek levels are rising.",
            instruction="Move to higher ground.",
            area="Pima County",
            expires="2099-01-01T00:00:00Z",
            source="National Weather Service",
        ),
        WeatherAlert(
            "flood-2",
            "Flood Warning",
            severity="Severe",
            headline="Flooding expected.",
            area="Maricopa County",
            expires="2098-01-01T00:00:00Z",
        ),
        WeatherAlert("wind-1", "Wind Advisory", severity="Minor"),
    ]

    selected = filtered_alerts(
        alerts,
        category="Flash flood and flood",
        event="Flood Warning",
        severity="Severe",
        text="Pima higher ground weather service",
    )
    digest = hazard_digest(alerts[:2])

    assert [alert.identifier for alert in selected] == ["flood-1"]
    assert [
        alert.identifier
        for alert in filtered_alerts([WeatherAlert("unknown", "Special Weather Statement")], severity="unknown")
    ] == ["unknown"]
    assert "Flood Warning: 2 alerts" in digest
    assert "Affected areas: 2 (Maricopa County; Pima County)" in digest
    assert any(line.startswith("Earliest known expiry:") for line in digest)


def test_alert_browser_filter_defaults_are_persisted_separately(tmp_path) -> None:
    store = WeatherStore(tmp_path)
    store.save_settings(
        WeatherSettings(
            severity_floor="all",
            muted_alert_events=["wind"],
            alert_browser_severity="severe",
            alert_browser_category="Flooding",
            alert_browser_event="Flood Warning",
            alert_browser_text="Pima County",
        )
    )

    restored = store.load_settings()

    assert restored.severity_floor == "all"
    assert restored.muted_alert_events == ["wind"]
    assert restored.alert_browser_severity == "severe"
    assert restored.alert_browser_category == "Flooding"
    assert restored.alert_browser_event == "Flood Warning"
    assert restored.alert_browser_text == "Pima County"


def test_muted_alert_terms_filter_display_and_notifications() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        settings = WeatherSettings(muted_alert_events=["Frost"])
        store = WeatherStore(Path(temporary))
        store.save_settings(settings)
        service = WeatherService(store, FixtureWeatherProvider())
        report = FixtureWeatherProvider().refresh(LOCATION)
        report.alerts[0].event = "Frost Advisory"
        assert service.filtered_alerts(report) == []
