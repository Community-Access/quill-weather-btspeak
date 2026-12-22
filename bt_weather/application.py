from __future__ import annotations

from pathlib import Path

from BTSpeak import host, script

from bt_weather.alert_browser import AlertBrowser
from bt_weather.extras import KeylessExtrasProvider
from bt_weather.fixtures import (
    FixtureAlertBrowser,
    FixtureExtrasProvider,
    FixtureHistoryProvider,
    FixtureWeatherProvider,
)
from bt_weather.models import WeatherLocation
from bt_weather.providers import OpenMeteoNwsProvider
from bt_weather.service import WeatherService
from bt_weather.storage import WeatherStore
from bt_weather.ui_bt import WeatherUI


def run(*, fixtures: bool = False) -> None:
    log = script.start_log(name="quill-weather-btspeak")
    data_dir = host.app_data_path("quill-weather-btspeak")
    store = WeatherStore(data_dir)
    provider = (
        FixtureWeatherProvider()
        if fixtures
        else OpenMeteoNwsProvider(data_dir / "weather-geocoding-cache.json")
    )
    history_provider = FixtureHistoryProvider() if fixtures else None
    extras_provider = FixtureExtrasProvider() if fixtures else KeylessExtrasProvider()
    alert_browser_provider = FixtureAlertBrowser() if fixtures else AlertBrowser(data_dir)
    service = WeatherService(store, provider, history_provider=history_provider)
    if fixtures and service.primary is None:
        service.add_location(
            WeatherLocation(
                identifier="fixture-tucson",
                name="Tucson, Arizona, US",
                latitude=32.2226,
                longitude=-110.9747,
                country_code="US",
                timezone="America/Phoenix",
            )
        )
    WeatherUI(
        service,
        log,
        extras_provider,
        alert_browser_provider,
    ).run(Path(__file__).resolve().parent.parent / "help")
