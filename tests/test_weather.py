from __future__ import annotations

import importlib.util
import sys
import tempfile
import types
import wave
from datetime import date
from pathlib import Path

import pytest
from bt_weather import __version__, date_query
from bt_weather.alert_sound import ensure_sound
from bt_weather.alert_sources import parse_canadian_alerts
from bt_weather.extras import (
    AroundSample,
    PollenLevels,
    around_text,
    clean_product_text,
    marine_text,
    outlook_at,
    parse_pollen,
)
from bt_weather.fixtures import FixtureHistoryProvider, FixtureWeatherProvider
from bt_weather.history import parse_past_day
from bt_weather.history_render import past_day_lines, range_lines, same_date_lines
from bt_weather.http import HttpError
from bt_weather.models import (
    AlertStatus,
    ReportStatus,
    WeatherLocation,
)
from bt_weather.providers import (
    OpenMeteoNwsProvider,
    parse_air_quality,
    parse_alerts,
    parse_forecast,
)
from bt_weather.release_notes import RELEASE_NOTES, release_note_lines
from bt_weather.render import (
    alert_summary_lines,
    current_report_lines,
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
    current_notes = "\n".join(release_note_lines(__version__)).casefold()
    assert "combined all locations report" in initial_notes
    assert "dots 3-5-6" not in initial_notes
    assert any(
        "dots 3-5-6" in line.casefold()
        for line in release_note_lines(__version__)
    )
    assert "does not change the default location" in current_notes


def test_location_navigation_uses_device_chord_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    dialogs = types.ModuleType("BTSpeak.dialogs")

    class MenuItem:
        def __init__(self, title: str, **_kwargs: object) -> None:
            self.title = title
            self.dependency = None

        def get_title(self) -> str:
            return self.title

    captured: dict[str, object] = {}

    def dynamic_menu(items: list[MenuItem], **kwargs: object) -> None:
        captured["items"] = items
        captured.update(kwargs)

    dialogs.DynamicMenuDialog = object
    dialogs.DynamicMenuItem = MenuItem
    dialogs.InputField = object
    dialogs.dynamic_menu = dynamic_menu
    btspeak = types.ModuleType("BTSpeak")
    btspeak.dialogs = dialogs
    btspeak.host = types.ModuleType("BTSpeak.host")
    btspeak.script = types.ModuleType("BTSpeak.script")
    curses = types.ModuleType("curses")
    curses.KEY_F13 = 1013
    curses.KEY_F14 = 1014
    monkeypatch.setitem(sys.modules, "BTSpeak", btspeak)
    monkeypatch.setitem(sys.modules, "BTSpeak.dialogs", dialogs)
    monkeypatch.setitem(sys.modules, "curses", curses)
    monkeypatch.delenv("BTSIM_ACTIVE", raising=False)

    spec = importlib.util.spec_from_file_location(
        "weather_ui_test", Path(__file__).parent.parent / "bt_weather" / "ui_bt.py"
    )
    assert spec is not None and spec.loader is not None
    ui_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ui_module)
    location = types.SimpleNamespace(identifier="one", label="Tucson")
    service = types.SimpleNamespace(locations=[location], primary_id="one")
    ui_module.WeatherUI(service, None, None).show_all_locations()

    keys = captured["global_keys"]
    assert set(keys) == {curses.KEY_F13, curses.KEY_F14}
    menu = types.SimpleNamespace(menu=captured["items"], selection=0)
    keys[curses.KEY_F14](menu=menu)
    assert menu.selection == 1
    keys[curses.KEY_F13](menu=menu)
    assert menu.selection == 0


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

    def fake_get_json(url: str):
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


def test_muted_alert_terms_filter_display_and_notifications() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        settings = WeatherSettings(muted_alert_events=["Frost"])
        store = WeatherStore(Path(temporary))
        store.save_settings(settings)
        service = WeatherService(store, FixtureWeatherProvider())
        report = FixtureWeatherProvider().refresh(LOCATION)
        report.alerts[0].event = "Frost Advisory"
        assert service.filtered_alerts(report) == []
