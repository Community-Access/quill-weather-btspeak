from __future__ import annotations

import os
import time
import wave
from datetime import date
from functools import partial
from logging import Logger
from pathlib import Path
from typing import Protocol

from BTSpeak import dialogs, host, script
from BTSpeak.dialogs import DynamicMenuDialog, DynamicMenuItem, InputField

from bt_weather import (
    __version__,
    alert_browser,
    alert_sound,
    date_query,
    place_catalog,
    recent_rain,
)
from bt_weather.alert_browser import AlertBrowser, AlertBrowserResult
from bt_weather.date_query import DateQueryError
from bt_weather.history_render import past_day_lines, range_lines, same_date_lines
from bt_weather.http import HttpError
from bt_weather.models import WeatherAlert, WeatherLocation, WeatherReport
from bt_weather.release_notes import RELEASE_NOTES, release_note_lines, release_versions
from bt_weather.render import (
    alert_detail_lines,
    alert_menu_label,
    alert_summary_lines,
    current_report_lines,
    friendly_time,
    hourly_lines,
    source_lines,
)
from bt_weather.service import WeatherService

NEXT_LOCATION_CHORD = "\u2834"
PREVIOUS_LOCATION_CHORD = "\u2826"


class AlertBrowserService(Protocol):
    def browse(self, scope: str, value: str = "") -> AlertBrowserResult: ...

    def for_location(self, location: WeatherLocation) -> AlertBrowserResult: ...

    def detail(
        self,
        result: AlertBrowserResult,
        alert: WeatherAlert,
    ) -> WeatherAlert: ...


class WeatherUI:
    def __init__(
        self,
        service: WeatherService,
        logger: Logger,
        extras,
        alert_browser_service: AlertBrowserService | None = None,
    ) -> None:
        self.service = service
        self.logger = logger
        self.extras = extras
        self.alert_browser = alert_browser_service or AlertBrowser(service.store.data_dir)
        self.report: WeatherReport | None = None
        self.help_directory: Path | None = None

    def run(self, help_directory: Path) -> None:
        self.help_directory = help_directory.resolve()
        host.push_app_context("quill-weather", help_dir=self.help_directory)
        try:
            self._show_whats_new_if_needed()
            dialogs.dynamic_menu(
                [
                    DynamicMenuItem("Current Weather", shortcut="c", action=self.show_current),
                    DynamicMenuItem("Active Alerts", shortcut="a", action=self.show_alerts),
                    DynamicMenuItem("Browse Alerts", shortcut="b", action=self.browse_alerts),
                    DynamicMenuItem("Hourly Forecast", shortcut="h", action=self.show_hourly),
                    DynamicMenuItem("All Locations", shortcut="o", action=self.show_all_locations),
                    DynamicMenuItem("Weather History", shortcut="y", action=self.show_history),
                    DynamicMenuItem("More Weather", shortcut="m", action=self.show_more_weather),
                    DynamicMenuItem("Locations", shortcut="l", action=self.manage_locations),
                    DynamicMenuItem("Settings", shortcut="s", action=self.settings),
                    DynamicMenuItem("Test Alert", shortcut="t", action=self.test_alert),
                    DynamicMenuItem("Provider Status", shortcut="p", action=self.provider_status),
                    DynamicMenuItem("Release Notes", shortcut="r", action=self.show_release_notes),
                ],
                title="Quill Weather",
            )
        finally:
            host.pop_app_context()

    def show_current(self) -> str | None:
        report = self._refresh()
        if report is None:
            return "Weather is not available."
        self.report = report
        self._view_lines(current_report_lines(report, self.service.settings))
        return None

    def show_hourly(self) -> str | None:
        report = self._refresh()
        if report is None:
            return "The hourly forecast is not available."
        self._view_lines(hourly_lines(report, self.service.settings))
        return None

    def show_all_locations(self) -> str | None:
        if not self.service.locations:
            dialogs.show_message("Add a location before checking all locations.")
            return None
        items = [
            DynamicMenuItem(
                "Read All Summaries",
                action=self._show_all_location_summaries,
            )
        ]
        for location in self.service.locations:
            marker = " (default)" if location.identifier == self.service.primary_id else ""
            items.append(
                DynamicMenuItem(
                    location.label + marker,
                    action=partial(self._show_saved_location, location.identifier),
                )
            )
        dialogs.dynamic_menu(
            items,
            title="All Locations",
            global_keys={
                NEXT_LOCATION_CHORD: partial(self._move_location_selection, 1),
                PREVIOUS_LOCATION_CHORD: partial(self._move_location_selection, -1),
            },
        )
        return None

    def _show_all_location_summaries(self) -> None:
        lines: list[str] = ["All Locations"]
        for location in self.service.locations:
            report = self._refresh(location, announce=True)
            if report is None:
                lines.append(f"{location.label}: weather is not available.")
                continue
            lines.extend(["", *current_report_lines(report, self.service.settings)])
        self._view_lines(lines)

    def _show_saved_location(self, identifier: str) -> None:
        location = next(
            (item for item in self.service.locations if item.identifier == identifier),
            None,
        )
        if location is None:
            dialogs.show_message("That saved location is no longer available.")
            return
        report = self._refresh(location, announce=True)
        if report is not None:
            self._view_lines(current_report_lines(report, self.service.settings))

    def show_release_notes(self) -> str | None:
        dialogs.dynamic_menu(
            [
                DynamicMenuItem(
                    f"Version {version}" + (" (current)" if version == __version__ else ""),
                    action=partial(self._show_release_notes_for, version),
                )
                for version in release_versions()
            ],
            title="Release Notes",
        )
        return None

    def _show_release_notes_for(self, version: str) -> None:
        self._view_lines(release_note_lines(version))

    def _show_whats_new_if_needed(self) -> None:
        if self.service.seen_release_version == __version__:
            return
        notes = RELEASE_NOTES.get(__version__)
        if notes is None:
            raise ValueError(f"Release notes are missing for version {__version__}.")
        self._view_lines(
            [
                f"What's New in Quill Weather {__version__}",
                "",
                *(f"- {note}" for note in notes),
            ]
        )
        self.service.mark_release_version_seen(__version__)

    def show_alerts(self) -> str | None:
        report = self._refresh()
        if report is None:
            return "Weather alerts are not available."
        alerts = self.service.filtered_alerts(report)
        if not alerts:
            dialogs.show_message(
                "\n".join(
                    alert_summary_lines(
                        report,
                        compact=self.service.settings.report_style == "compact",
                    )
                )
            )
            return None
        dialogs.dynamic_menu(
            [
                DynamicMenuItem(
                    title=alert_menu_label(alert),
                    action=partial(self._open_alert, alert.identifier),
                )
                for alert in alerts
            ],
            title=f"Active Alerts for {report.location.label}",
        )
        return None

    def browse_alerts(self) -> str | None:
        selected_scope = dialogs.request_choice(
            {
                "nws": "All U.S. National Weather Service areas",
                "state": "U.S. state or territory",
                "canada": "Canada",
                "norway": "Norway",
                "country": "MeteoAlarm country",
                "place": "Search a city, postal code, address, named place, or coordinates",
            },
            "Choose an alert area",
        )
        if selected_scope is None:
            return "Alert browsing canceled."
        scope = selected_scope.key
        try:
            if scope == "state":
                state = dialogs.request_input("Two-letter U.S. state or territory code")
                if state is None:
                    return "Alert browsing canceled."
                with dialogs.activity("Checking regional alerts"):
                    result = self.alert_browser.browse("state", state)
            elif scope == "canada":
                with dialogs.activity("Checking Canadian alerts"):
                    result = self.alert_browser.browse("canada")
            elif scope == "norway":
                with dialogs.activity("Checking Norway alerts"):
                    result = self.alert_browser.browse("norway")
            elif scope == "country":
                country = dialogs.request_choice(
                    alert_browser.country_choices(),
                    "Choose a MeteoAlarm country",
                )
                if country is None:
                    return "Alert browsing canceled."
                with dialogs.activity("Checking country alerts"):
                    result = self.alert_browser.browse("country", country.key)
            elif scope == "place":
                result = self._browse_place_alerts()
                if isinstance(result, str):
                    return result
            else:
                with dialogs.activity("Checking National Weather Service alerts"):
                    result = self.alert_browser.browse("nws")
        except (HttpError, ValueError) as error:
            return str(error)
        except Exception:
            self.logger.exception("alert browser request failed")
            return "The selected alert sources could not be checked."
        self._show_alert_browser_result(result)
        return None

    def _browse_place_alerts(self) -> AlertBrowserResult | str:
        query = dialogs.request_input(
            "Search for a city, postal code, address, named place, or latitude, longitude"
        )
        if query is None:
            return "Alert browsing canceled."
        matches = self.service.search_locations(query)
        if matches.error:
            return matches.error
        if not matches.locations:
            return "No places matched. Try a city and country, postal code, or coordinates."
        if len(matches.locations) == 1:
            location = matches.locations[0]
        else:
            choices = {
                str(index): location.label
                for index, location in enumerate(matches.locations, start=1)
            }
            selected = dialogs.request_choice(choices, "Confirm the alert location")
            if selected is None:
                return "Alert browsing canceled."
            location = matches.locations[int(selected.key) - 1]
        if not location.country_code:
            provider = dialogs.request_choice(
                {
                    "US": "United States: National Weather Service point alerts",
                    "CA": "Canada: Environment and Climate Change Canada point alerts",
                    "NO": "Norway: MET Norway point alerts",
                    "country": "MeteoAlarm country-wide alerts",
                },
                "Choose the alert coverage for these coordinates",
            )
            if provider is None:
                return "Alert browsing canceled."
            if provider.key == "country":
                country = dialogs.request_choice(
                    alert_browser.country_choices(),
                    "Choose the MeteoAlarm country",
                )
                if country is None:
                    return "Alert browsing canceled."
                location.country_code = country.key
            else:
                location.country_code = provider.key
        with dialogs.activity(f"Checking alerts for {location.label}"):
            result = self.alert_browser.for_location(location)
        if matches.attribution:
            result.note = " ".join(
                part
                for part in (
                    result.note,
                    f"Location search source: {matches.attribution}.",
                )
                if part
            )
        return result

    def _show_alert_browser_result(self, result: AlertBrowserResult) -> None:
        lines = [
            f"Alert area: {result.area}",
            f"Alert source: {result.source}",
            f"Alert result: {result.status}",
            f"Checked: {friendly_time(result.checked_at)}",
            f"Active alerts: {len(result.alerts)}",
        ]
        if result.status == "empty":
            lines.append("No active alerts were returned.")
        if result.note:
            lines.append(result.note)
        self._view_lines(lines)
        if not result.alerts:
            return
        settings = self.service.settings
        category_choices = alert_browser.hazard_choices(
            result.alerts,
            settings.alert_browser_category,
        )
        category_default = (
            settings.alert_browser_category
            if settings.alert_browser_category in category_choices
            else ""
        )
        filters = dialogs.request_form(
            [
                InputField(
                    key="severity",
                    prompt="Severity",
                    field_type="choice",
                    choices={
                        "": "Any severity",
                        "extreme": "Extreme",
                        "severe": "Severe",
                        "moderate": "Moderate",
                        "minor": "Minor",
                        "unknown": "Unknown",
                    },
                    default_text=settings.alert_browser_severity,
                ),
                InputField(
                    key="category",
                    prompt="Hazard category",
                    field_type="choice",
                    choices=category_choices,
                    default_text=category_default,
                ),
                InputField(
                    key="event",
                    prompt="Specific event",
                    field_type="choice",
                    choices=alert_browser.event_choices(
                        result.alerts,
                        settings.alert_browser_event,
                    ),
                    default_text=settings.alert_browser_event,
                ),
                InputField(
                    key="text",
                    prompt="Search hazard, area, issuer, or alert text",
                    default_text=settings.alert_browser_text,
                ),
                InputField(
                    key="save_defaults",
                    prompt="Save these browser-filter defaults",
                    field_type="bool",
                    default_bool=False,
                ),
                InputField(key="show", prompt="Show matching alerts", field_type="submit"),
            ]
        )
        if filters is None:
            return
        selected = alert_browser.filtered_alerts(
            result.alerts,
            text=str(filters.get("text", "")),
            category=str(filters.get("category", "")),
            event=str(filters.get("event", "")),
            severity=str(filters.get("severity", "")),
        )
        if filters.get("save_defaults"):
            settings.alert_browser_severity = str(filters.get("severity", ""))
            settings.alert_browser_category = str(filters.get("category", ""))
            settings.alert_browser_event = str(filters.get("event", ""))
            settings.alert_browser_text = str(filters.get("text", ""))
            self.service.save_settings()
        if not selected:
            self._view_lines(["No alerts match those filters.", f"Alert source: {result.source}"])
            return
        items = [
            DynamicMenuItem(
                "Hazard Summary",
                action=partial(self._show_hazard_summary, selected),
            ),
            *[
                DynamicMenuItem(
                    alert_menu_label(alert),
                    action=partial(self._open_browsed_alert, result, alert),
                )
                for alert in selected
            ],
        ]
        dialogs.dynamic_menu(items, title=f"Alerts for {result.area}")

    def _show_hazard_summary(
        self,
        alerts: list[WeatherAlert],
        menu: DynamicMenuDialog | None = None,
    ) -> None:
        self._view_lines(alert_browser.hazard_digest(alerts))

    def _open_browsed_alert(
        self,
        result: AlertBrowserResult,
        alert: WeatherAlert,
        menu: DynamicMenuDialog | None = None,
    ) -> None:
        try:
            detailed = self.alert_browser.detail(result, alert)
            self._view_lines(
                alert_detail_lines(detailed, self.service.settings.report_style)
            )
        except (HttpError, ValueError) as error:
            dialogs.show_message(str(error))
        except Exception:
            self.logger.exception("alert detail could not be opened")
            dialogs.show_message("The full alert text could not be opened.")

    def manage_locations(self) -> str | None:
        while True:
            choice = dialogs.dynamic_menu(
                self._location_menu_items(),
                title="Locations",
                global_keys={
                    NEXT_LOCATION_CHORD: partial(self._move_managed_location, 1),
                    PREVIOUS_LOCATION_CHORD: partial(self._move_managed_location, -1),
                },
            )
            if choice is None:
                return None

    def _location_menu_items(self) -> list[DynamicMenuItem]:
        items = [
            DynamicMenuItem("Current Location", shortcut="c", action=self.add_current_location),
            DynamicMenuItem("Add Location", shortcut="a", action=self.add_location),
            DynamicMenuItem("Browse Countries", shortcut="b", action=self.browse_countries),
        ]
        for location in self.service.locations:
            marker = " (default)" if location.identifier == self.service.primary_id else ""
            items.append(
                DynamicMenuItem(
                    title=location.label + marker,
                    action=partial(self._choose_location, location.identifier),
                    delete=partial(self._delete_location, location.identifier),
                )
            )
        return items

    def _move_managed_location(
        self,
        direction: int,
        menu: DynamicMenuDialog,
    ) -> str:
        selected = menu.selection - 3
        if not 0 <= selected < len(self.service.locations):
            return "Select a saved location before reordering."
        location = self.service.locations[selected]
        if not self.service.move_location(location.identifier, direction):
            return (
                "That location is already last."
                if direction > 0
                else "That location is already first."
            )
        selected_index = next(
            index
            for index, item in enumerate(self.service.locations)
            if item.identifier == location.identifier
        )
        menu.menu[:] = self._location_menu_items()
        menu.selection = selected_index + 3
        return f"Moved {location.label} {'down' if direction > 0 else 'up'}."

    def browse_countries(self) -> str | None:
        country = dialogs.request_choice(
            place_catalog.country_choices(),
            "Choose a country",
        )
        if country is None:
            return "Country browsing canceled."
        country_name = place_catalog.country_choices()[country.key]
        locations = place_catalog.locations_for_country(country.key)
        if not locations:
            return f"No bundled city list is available for {country_name}."
        choices = {
            str(index): location.label
            for index, location in enumerate(locations, start=1)
        }
        if len(locations) == 1:
            location = locations[0]
        else:
            selected = dialogs.request_choice(choices, f"Choose a city in {country_name}")
            if selected is None:
                return "Country browsing canceled."
            location = locations[int(selected.key) - 1]
        return self._save_location(location, "bundled country/city list")

    def add_location(self) -> str | None:
        query = dialogs.request_input(
            "Search city, address, postal code, coordinates, or NWS zone code"
        )
        if query is None:
            return "Add location canceled."
        result = self.service.search_locations(query)
        if result.error:
            return result.error
        if not result.locations:
            return "No locations matched that search."
        if len(result.locations) == 1:
            location = result.locations[0]
        else:
            choices = {
                str(index): location.label
                for index, location in enumerate(result.locations, start=1)
            }
            selected = dialogs.request_choice(choices, "Choose a location")
            if selected is None:
                return "Add location canceled."
            location = result.locations[int(selected.key) - 1]
        return self._save_location(location, result.attribution)

    def _save_location(self, location: WeatherLocation, attribution: str = "") -> str:
        existing = self.service.matching_location(location)
        if existing is not None:
            message = f"{existing.label} is already saved."
        else:
            saved = self.service.add_location(location)
            self.logger.info("saved location %s", saved.identifier)
            message = self._saved_location_message(saved)
        if attribution:
            message += f" Location source: {attribution}."
        return message

    def add_current_location(self) -> str | None:
        try:
            from BTSpeak import geolocation

            found = geolocation.get_location()
        except Exception as error:  # noqa: BLE001 - platform failures must be reported to the user.
            self.logger.warning("current location failed: %s", type(error).__name__)
            return "The current location could not be determined."
        label = ", ".join(
            part
            for part in (
                found.city,
                found.region,
                found.country_code,
            )
            if part
        ) or "Current Location"
        location = WeatherLocation(
            identifier="current",
            name=label,
            latitude=found.latitude,
            longitude=found.longitude,
            country_code=found.country_code,
            timezone=found.timezone,
        )
        return self._save_location(location)

    def _saved_location_message(self, saved: WeatherLocation) -> str:
        primary = self.service.primary
        if primary is None or primary.identifier == saved.identifier:
            return f"{saved.label} is your default location."
        return f"{saved.label} was saved. {primary.label} remains your default location."

    def settings(self) -> str | None:
        result = dialogs.request_form(
            [
                InputField(
                    key="temperature_unit",
                    prompt="Temperature unit",
                    field_type="choice",
                    choices={"F": "Fahrenheit", "C": "Celsius"},
                    default_text=self.service.settings.temperature_unit,
                ),
                InputField(
                    key="wind_unit",
                    prompt="Wind unit",
                    field_type="choice",
                    choices={
                        "mph": "Miles per hour",
                        "km/h": "Kilometers per hour",
                        "kts": "Knots",
                        "m/s": "Meters per second",
                    },
                    default_text=self.service.settings.wind_unit,
                ),
                InputField(
                    key="hourly_hours",
                    prompt="Hourly forecast hours",
                    default_text=str(self.service.settings.hourly_hours),
                    validate=lambda value: _integer_between(value, 1, 48),
                    format_hint="Enter a number from 1 to 48.",
                ),
                InputField(
                    key="daily_days",
                    prompt="Daily forecast days",
                    default_text=str(self.service.settings.daily_days),
                    validate=lambda value: _integer_between(value, 1, 10),
                    format_hint="Enter a number from 1 to 10.",
                ),
                InputField(
                    key="severity_floor",
                    prompt="Minimum alert severity",
                    field_type="choice",
                    choices={
                        "all": "All",
                        "minor": "Minor",
                        "moderate": "Moderate",
                        "severe": "Severe",
                        "extreme": "Extreme",
                    },
                    default_text=self.service.settings.severity_floor,
                ),
                InputField(
                    key="alert_sound_enabled",
                    prompt="Play a sound for new alerts",
                    field_type="bool",
                    default_bool=self.service.settings.alert_sound_enabled,
                ),
                InputField(
                    key="muted_alert_events",
                    prompt="Mute alert names, separated by commas",
                    default_text=", ".join(self.service.settings.muted_alert_events),
                    format_hint=(
                        "For example: air quality alert, frost advisory. "
                        "Mute terms apply to alert display and alert sound."
                    ),
                ),
                InputField(
                    key="alert_sound_repeats",
                    prompt="Alert sound repetitions",
                    default_text=str(self.service.settings.alert_sound_repeats),
                    validate=lambda value: _integer_between(value, 1, 5),
                    format_hint="Enter a number from 1 to 5.",
                ),
                InputField(
                    key="history_years",
                    prompt="Years in same-date history",
                    default_text=str(self.service.settings.history_years),
                    validate=lambda value: _integer_between(value, 1, 85),
                    format_hint="Enter a number from 1 to 85.",
                ),
                InputField(
                    key="report_style",
                    prompt="Report style",
                    field_type="choice",
                    choices={"sentences": "Sentences", "compact": "Compact"},
                    default_text=self.service.settings.report_style,
                ),
                InputField(
                    key="show_uv_index",
                    prompt="Show UV index",
                    field_type="bool",
                    default_bool=self.service.settings.show_uv_index,
                ),
                InputField(
                    key="show_sun_times",
                    prompt="Show sunrise and sunset",
                    field_type="bool",
                    default_bool=self.service.settings.show_sun_times,
                ),
                InputField(
                    key="show_moon",
                    prompt="Show moon phase",
                    field_type="bool",
                    default_bool=self.service.settings.show_moon,
                ),
                InputField(
                    key="show_air_quality",
                    prompt="Show air quality",
                    field_type="bool",
                    default_bool=self.service.settings.show_air_quality,
                ),
                InputField(
                    key="show_local_time",
                    prompt="Show local time at the location",
                    field_type="bool",
                    default_bool=self.service.settings.show_local_time,
                ),
                InputField(key="save", prompt="Save settings", field_type="submit"),
            ]
        )
        if result is None:
            return "Settings canceled."
        self.service.settings.temperature_unit = str(result["temperature_unit"])
        self.service.settings.wind_unit = str(result["wind_unit"])
        self.service.settings.hourly_hours = int(result["hourly_hours"])
        self.service.settings.daily_days = int(result["daily_days"])
        self.service.settings.severity_floor = str(result["severity_floor"])
        self.service.settings.alert_sound_enabled = bool(result["alert_sound_enabled"])
        self.service.settings.muted_alert_events = [
            item.strip()
            for item in str(result["muted_alert_events"]).split(",")
            if item.strip()
        ]
        self.service.settings.alert_sound_repeats = int(result["alert_sound_repeats"])
        self.service.settings.history_years = int(result["history_years"])
        self.service.settings.report_style = str(result["report_style"])
        self.service.settings.show_uv_index = bool(result["show_uv_index"])
        self.service.settings.show_sun_times = bool(result["show_sun_times"])
        self.service.settings.show_moon = bool(result["show_moon"])
        self.service.settings.show_air_quality = bool(result["show_air_quality"])
        self.service.settings.show_local_time = bool(result["show_local_time"])
        self.service.save_settings()
        return "Settings saved."

    def test_alert(self) -> str | None:
        alert = WeatherAlert(
            identifier="",
            event="Test Weather Alert",
            severity="Severe",
            urgency="Immediate",
            headline="This is a test of the Quill Weather alert sound and speech.",
            description=(
                "No action is needed. This test does not create, clear, or acknowledge a real alert."
            ),
            instruction="Press Escape after reviewing this test.",
            source="Quill Weather for BT Speak",
        )
        self._announce_alerts([alert], persist=False)
        self._view_lines(
            alert_detail_lines(alert, self.service.settings.report_style)
        )
        return None

    def show_history(self) -> str | None:
        dialogs.dynamic_menu(
            [
                DynamicMenuItem("Weather on a Past Date", shortcut="p", action=self.past_date),
                DynamicMenuItem("Same Date over the Years", shortcut="s", action=self.same_date_history),
                DynamicMenuItem("Date Range", shortcut="r", action=self.range_history),
            ],
            title="Weather History",
        )
        return None

    def show_more_weather(self) -> str | None:
        dialogs.dynamic_menu(
            [
                DynamicMenuItem("Weather Around Me", shortcut="a", action=self.weather_around),
                DynamicMenuItem("Latest Station Reading", shortcut="n", action=self.station_reading),
                DynamicMenuItem("Recent Rain", shortcut="r", action=self.recent_rain),
                DynamicMenuItem("Recent Rain Details", shortcut="d", action=self.recent_rain_details),
                DynamicMenuItem("Forecast Discussion", shortcut="f", action=self.forecast_discussion),
                DynamicMenuItem("Hazardous Weather Outlook", shortcut="h", action=self.hazardous_outlook),
                DynamicMenuItem("Pollen", shortcut="p", action=self.pollen),
                DynamicMenuItem("Marine Conditions", shortcut="m", action=self.marine),
                DynamicMenuItem("Tropical Storms", shortcut="t", action=self.tropical_storms),
                DynamicMenuItem(
                    "Severe Storm Outlook",
                    shortcut="v",
                    action=self.severe_outlook,
                ),
                DynamicMenuItem(
                    "Warmer or Colder than Usual",
                    shortcut="u",
                    action=self.compared_with_usual,
                ),
            ],
            title="More Weather",
        )
        return None

    def weather_around(self) -> str | None:
        return self._extra_lines(
            "Checking weather around you",
            lambda location: self.extras.around(
                location,
                compact=self.service.settings.report_style == "compact",
            ),
        )

    def station_reading(self) -> str | None:
        return self._extra_lines(
            "Checking nearby stations",
            lambda location: self.extras.latest_station(
                location,
                compact=self.service.settings.report_style == "compact",
                metric=self.service.settings.temperature_unit == "C",
                temperature_unit=self.service.settings.temperature_unit,
                wind_unit=self.service.settings.wind_unit,
            ),
        )

    def recent_rain(self) -> str | None:
        return self._extra_lines(
            "Checking recent rain",
            lambda location: self.extras.recent_rain(
                location,
                metric=self.service.settings.temperature_unit == "C",
            ),
        )

    def recent_rain_details(self) -> str | None:
        if self.service.primary is None:
            return "Add a location first."
        window = dialogs.request_choice(
            dict(recent_rain.WINDOW_CHOICES),
            "Choose the end of the 24-hour window, in the location's local time",
        )
        if window is None:
            return "Recent rain details canceled."
        end_hour = None if window.key == "latest" else int(window.key)
        return self._extra_lines(
            "Checking recent rain details",
            lambda location: self.extras.recent_rain_details(
                location,
                metric=self.service.settings.temperature_unit == "C",
                end_hour=end_hour,
            ),
        )

    def forecast_discussion(self) -> str | None:
        return self._extra_lines(
            "Loading the forecast discussion",
            lambda location: self.extras.nws_product(location, "AFD"),
        )

    def hazardous_outlook(self) -> str | None:
        return self._extra_lines(
            "Loading the hazardous weather outlook",
            lambda location: self.extras.nws_product(location, "HWO"),
        )

    def pollen(self) -> str | None:
        return self._extra_lines(
            "Checking pollen",
            lambda location: self.extras.pollen(
                location,
                compact=self.service.settings.report_style == "compact",
            ),
        )

    def marine(self) -> str | None:
        return self._extra_lines(
            "Checking marine conditions",
            lambda location: self.extras.marine(
                location,
                compact=self.service.settings.report_style == "compact",
            ),
        )

    def tropical_storms(self) -> str | None:
        return self._extra_lines(
            "Checking tropical storms",
            lambda location: self.extras.tropical_storms(
                location,
                compact=self.service.settings.report_style == "compact",
            ),
        )

    def severe_outlook(self) -> str | None:
        return self._extra_lines(
            "Checking the severe storm outlook",
            lambda location: self.extras.severe_outlook(
                location,
                compact=self.service.settings.report_style == "compact",
            ),
        )

    def compared_with_usual(self) -> str | None:
        location = self.service.primary
        if location is None:
            return "Add a location first."
        try:
            today = date.today()
            with dialogs.activity("Comparing with history"):
                report = self._refresh(location, announce=False)
                result = self.service.history_same_date(today.month, today.day)
            if report is None or not report.daily or report.daily[0].high_f is None:
                return "Today's forecast high is not available."
            today_c = (report.daily[0].high_f - 32) * 5 / 9
            past = [
                row.high_c
                for row in result.days
                if row.high_c is not None and row.date[:4] != str(today.year)
            ]
            if not past:
                return "No earlier years are available for this date."
            usual_c = sum(past) / len(past)
            difference_c = today_c - usual_c
            difference = (
                round(abs(difference_c))
                if self.service.settings.temperature_unit == "C"
                else round(abs(difference_c) * 9 / 5)
            )
            if difference < 3:
                text = "Today is about as warm as usual for this date."
            else:
                text = (
                    f"Today's forecast high is about {difference} degrees "
                    f"{'warmer' if difference_c > 0 else 'colder'} than the "
                    f"average of {len(past)} earlier years."
                )
            if self.service.settings.report_style == "compact":
                self._view_lines(
                    [
                        "Warmer or colder than usual",
                        text.removesuffix("."),
                        f"Years compared: {len(past)}",
                        "Source: Open-Meteo historical reanalysis",
                    ]
                )
            else:
                self._view_lines(
                    [
                        text,
                        f"Years compared: {len(past)}.",
                        "Comparison data: Open-Meteo historical reanalysis.",
                    ]
                )
        except (DateQueryError, HttpError, ValueError) as error:
            return str(error)
        except Exception:
            self.logger.exception("usual-temperature comparison failed")
            return "The comparison with usual weather could not be completed."
        return None

    def _extra_lines(self, message: str, work) -> str | None:
        location = self.service.primary
        if location is None:
            return "Add a location first."
        try:
            with dialogs.activity(message):
                result = work(location)
            lines = result if isinstance(result, list) else [str(result)]
            self._view_lines(lines)
        except HttpError as error:
            return str(error)
        except Exception:
            self.logger.exception("extra weather feature failed")
            return "That weather source could not be checked."
        return None

    def past_date(self) -> str | None:
        raw = dialogs.request_input(
            "Past date, such as 2011-03-14 or 3 months ago"
        )
        if raw is None:
            return "History canceled."
        try:
            query = date_query.parse(raw, today=date.today())
            if query.is_range:
                return "Past Date needs one day. Use Date Range for a span."
            note = date_query.check(query.start, today=date.today())
            with dialogs.activity("Loading past weather"):
                day = self.service.history_day(query.start)
            lines = past_day_lines(
                day,
                self.service.primary.label if self.service.primary else "",
                self.service.settings.temperature_unit,
                report_style=self.service.settings.report_style,
            )
            if query.note or note:
                lines = [text for text in (query.note, note) if text] + [""] + lines
            self._view_lines(lines)
        except (DateQueryError, HttpError, ValueError) as error:
            return str(error)
        except Exception:
            self.logger.exception("past-date history failed")
            return "Weather history could not be fetched."
        return None

    def same_date_history(self) -> str | None:
        raw = dialogs.request_input(
            "Date to compare, such as March 14 or 2011-03-14"
        )
        if raw is None:
            return "History canceled."
        try:
            query = date_query.parse(raw, today=date.today())
            target = query.start
            note = date_query.check(target, today=date.today())
            with dialogs.activity("Loading same-date history"):
                result = self.service.history_same_date(target.month, target.day)
            lines = same_date_lines(
                result,
                target.month,
                target.day,
                self.service.settings.temperature_unit,
                self.service.settings.report_style,
            )
            if query.note or note:
                lines = [text for text in (query.note, note) if text] + [""] + lines
            self._view_lines(lines)
        except (DateQueryError, HttpError, ValueError) as error:
            return str(error)
        except Exception:
            self.logger.exception("same-date history failed")
            return "Weather history could not be fetched."
        return None

    def range_history(self) -> str | None:
        start_text = dialogs.request_input("Range start date")
        if start_text is None:
            return "History canceled."
        end_text = dialogs.request_input("Range end date")
        if end_text is None:
            return "History canceled."
        try:
            start = date_query.parse(start_text, today=date.today()).start
            end = date_query.parse(end_text, today=date.today()).end
            with dialogs.activity("Loading date range"):
                result = self.service.history_range(start, end)
            self._view_lines(
                range_lines(
                    result,
                    self.service.settings.temperature_unit,
                    self.service.settings.report_style,
                )
            )
        except (DateQueryError, HttpError, ValueError) as error:
            return str(error)
        except Exception:
            self.logger.exception("date-range history failed")
            return "Weather history could not be fetched."
        return None

    def provider_status(self) -> str | None:
        report = self.report or self.service.load_cached(self.service.primary)
        if report is not None:
            self._view_lines(source_lines(report) + self._platform_status_lines())
            return None
        status = self.service.store.load_provider_status()
        if status:
            self._view_lines(
                [
                    f"Weather source: {status.get('report_source', 'unknown')}",
                    f"Weather status: {status.get('report_status', 'unknown')}",
                    f"Alert source: {status.get('alert_source', 'unknown')}",
                    f"Alert status: {status.get('alert_status', 'unknown')}",
                    f"Checked: {status.get('checked_at', 'never')}",
                    str(status.get("note", "")),
                    *self._platform_status_lines(),
                ]
            )
            return None
        self._view_lines(
            ["No provider has been checked yet.", *self._platform_status_lines()]
        )
        return None

    @staticmethod
    def _platform_status_lines() -> list[str]:
        return [
            "Background alert checks: unavailable in the current BT Code sandbox.",
            "Alerts are checked only while this project is open.",
            (
                "The package includes a Blazie platform request for a managed scheduler "
                "and accessible deduplicated notifications."
            ),
            "No background service is installed by this project.",
        ]

    def _move_location_selection(
        self,
        direction: int,
        menu: DynamicMenuDialog,
    ) -> str:
        visible = [
            index
            for index, item in enumerate(menu.menu)
            if item.dependency is None or item.dependency()
        ]
        if not visible:
            raise RuntimeError("The All Locations menu has no available entries.")
        try:
            current = visible.index(menu.selection)
        except ValueError:
            current = 0
        menu.selection = visible[(current + direction) % len(visible)]
        return menu.menu[menu.selection].get_title()

    def _view_lines(self, lines: list[str] | str) -> None:
        if self.help_directory is None:
            raise RuntimeError("Quill Weather help is unavailable before the app starts.")
        rendered_lines = lines.splitlines() if isinstance(lines, str) else lines
        if not rendered_lines:
            return
        output_path = Path(script.getTemporaryDirectory()) / "quill-weather-output.txt"
        output_path.write_text("\n".join(rendered_lines) + "\n", encoding="utf-8")
        if os.environ.get("BTSIM_ACTIVE") == "1":
            # The simulator's view_file shim does not implement app-specific help arguments.
            dialogs.view_file(output_path)
            return
        dialogs.view_file(
            output_path,
            help_dir=self.help_directory,
            help_topic="quill-weather",
        )

    def _refresh(
        self,
        location: WeatherLocation | None = None,
        *,
        announce: bool = True,
    ) -> WeatherReport | None:
        location = location or self.service.primary
        if location is None:
            dialogs.show_message("Add a location before checking the weather.")
            self.add_location()
            location = self.service.primary
            if location is None:
                return None
        with dialogs.activity("Refreshing weather"):
            try:
                report = self.service.refresh(location)
            except HttpError as error:
                dialogs.show_message(str(error))
                return None
            except ValueError as error:
                dialogs.show_message(str(error))
                return None
            except Exception:
                self.logger.exception("weather refresh failed")
                dialogs.show_message("The weather could not be refreshed.")
                return None
        self.logger.info("weather refreshed location=%s", location.identifier)
        self.report = report
        if announce and report.alert_evidence.status.value == "current":
            self._announce_alerts(self.service.filtered_alerts(report), persist=True)
        return report

    def _announce_alerts(
        self,
        alerts: list[WeatherAlert],
        *,
        persist: bool,
    ) -> None:
        fresh = list(alerts) if not persist else self.service.unnotified_alerts(alerts)
        if not fresh:
            return
        fresh.sort(key=lambda alert: alert.priority)
        if self.service.settings.alert_sound_enabled:
            try:
                duration = alert_sound.play(
                    self.service.store.data_dir,
                    self.service.settings.alert_sound_repeats,
                )
                if os.environ.get("BTSIM_ACTIVE") != "1":
                    time.sleep(duration)
            except (OSError, wave.Error):
                self.logger.exception("alert sound could not be played")
        if len(fresh) == 1:
            alert = fresh[0]
            spoken = f"New weather alert: {alert.event}. {alert.headline}".strip()
        else:
            spoken = (
                f"{len(fresh)} new weather alerts. "
                f"The most urgent is {fresh[0].event}. {fresh[0].headline}"
            )
        host.say_brl(spoken, immediate=True, wait=True, as_ui=True)
        if persist:
            self.service.mark_alerts_notified(fresh)

    def _open_alert(
        self,
        identifier: str,
        menu: DynamicMenuDialog | None = None,
    ) -> None:
        report = self.report
        if report is None:
            return
        alert = next((item for item in report.alerts if item.identifier == identifier), None)
        if alert is not None:
            self._view_lines(
                alert_detail_lines(alert, self.service.settings.report_style)
            )

    def _choose_location(
        self,
        identifier: str,
        menu: DynamicMenuDialog | None = None,
    ) -> None:
        if self.service.set_primary(identifier):
            dialogs.show_message("Default location changed.")

    def _delete_location(
        self,
        identifier: str,
        menu: DynamicMenuDialog | None = None,
    ) -> None:
        location = next(
            (item for item in self.service.locations if item.identifier == identifier),
            None,
        )
        if location is None:
            return
        if not dialogs.request_confirmation(f"Delete {location.label}?", default=False):
            return
        if self.service.remove_location(identifier) and menu is not None:
            menu.menu[:] = [
                DynamicMenuItem("Current Location", shortcut="c", action=self.add_current_location),
                DynamicMenuItem("Add Location", shortcut="a", action=self.add_location),
                *[
                    DynamicMenuItem(
                        title=item.label
                        + (" (default)" if item.identifier == self.service.primary_id else ""),
                        action=partial(self._choose_location, item.identifier),
                        delete=partial(self._delete_location, item.identifier),
                    )
                    for item in self.service.locations
                ],
            ]


def _integer_between(value: str, minimum: int, maximum: int) -> bool:
    try:
        number = int(value)
    except ValueError:
        return False
    return minimum <= number <= maximum
