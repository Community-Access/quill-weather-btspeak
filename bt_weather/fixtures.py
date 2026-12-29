from __future__ import annotations

from datetime import date, timedelta

from bt_weather.alert_browser import AlertBrowserResult
from bt_weather.history import HistoryDay, HistoryHour, HistoryResult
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
)


class FixtureWeatherProvider:
    def search_locations(self, query: str) -> LocationResult:
        location = WeatherLocation(
            identifier="fixture-tucson",
            name="Tucson, Arizona, US",
            latitude=32.2226,
            longitude=-110.9747,
            country_code="US",
            timezone="America/Phoenix",
        )
        if not query.strip() or query.lower() not in "tucson arizona":
            return LocationResult(locations=[])
        return LocationResult(locations=[location])

    def refresh(self, location: WeatherLocation) -> WeatherReport:
        alert = WeatherAlert(
            identifier="fixture-alert-1",
            event="Severe Thunderstorm Warning",
            severity="Severe",
            urgency="Immediate",
            headline="Severe thunderstorm warning until 4:30 PM MST.",
            description=(
                "Fixture alert text. Damaging winds and large hail are possible in the warned area."
            ),
            instruction="Move indoors to a sturdy building and stay away from windows.",
            area="Pima County",
            sent="2026-12-10T20:00:00+00:00",
            expires="2026-12-10T23:30:00+00:00",
        )
        return WeatherReport(
            location=location,
            current=CurrentConditions(
                temperature_f=76.0,
                feels_like_f=75.0,
                humidity_percent=32.0,
                cloud_cover_percent=40.0,
                pressure_inhg=29.8,
                wind_speed_mph=12.0,
                wind_gust_mph=20.0,
                wind_direction_degrees=230.0,
                condition="partly cloudy",
                observed_at="2026-12-10T13:00:00-07:00",
            ),
            hourly=[
                HourlyPeriod("2026-12-10T14:00:00-07:00", 78, 15, 2, "partly cloudy"),
                HourlyPeriod("2026-12-10T15:00:00-07:00", 80, 25, 61, "light rain"),
                HourlyPeriod("2026-12-10T16:00:00-07:00", 77, 45, 95, "thunderstorm"),
            ],
            daily=[
                DailyPeriod(
                    "2026-12-10",
                    81,
                    53,
                    45,
                    95,
                    "2026-12-10T07:10:00-07:00",
                    "2026-12-10T17:20:00-07:00",
                    3.5,
                    "thunderstorm",
                ),
                DailyPeriod(
                    "2026-12-11",
                    74,
                    49,
                    10,
                    1,
                    "2026-12-11T07:11:00-07:00",
                    "2026-12-11T17:20:00-07:00",
                    4.0,
                    "mainly clear",
                ),
            ],
            alerts=[alert],
            air_quality=AirQuality(
                us_aqi=62,
                pm2_5=12.4,
                category="Moderate",
            ),
            report_evidence=SourceEvidence(
                name="Fixture Open-Meteo",
                status=ReportStatus.CURRENT,
                checked_at="2026-12-10T20:01:00+00:00",
            ),
            alert_evidence=AlertEvidence(
                source="Fixture National Weather Service",
                status=AlertStatus.CURRENT,
                checked_at="2026-12-10T20:01:05+00:00",
            ),
        )


class FixtureHistoryProvider:
    def past_day(self, location, day, *, today=None) -> HistoryDay:
        return self._day(day)

    def same_date(self, location, month, day, years, *, today=None) -> HistoryResult:
        current = today or date.today()
        records = [
            self._day(date(current.year - offset, month, day), offset)
            for offset in range(min(years, 5))
        ]
        return HistoryResult(
            place=location.label,
            days=records,
            sources={"archive"},
            requests=len(records),
        )

    def date_range(self, location, start, end, *, today=None) -> HistoryResult:
        records = [
            self._day(start + timedelta(days=offset), offset)
            for offset in range((end - start).days + 1)
        ]
        return HistoryResult(
            place=location.label,
            days=records,
            sources={"archive"},
            requests=1,
        )

    @staticmethod
    def _day(day: date, offset: int = 0) -> HistoryDay:
        return HistoryDay(
            date=day.isoformat(),
            source="archive",
            code=1,
            high_c=26 + offset,
            low_c=12 + offset / 2,
            feels_high_c=25 + offset,
            feels_low_c=11 + offset / 2,
            precipitation_mm=0 if offset % 2 else 4.2,
            snowfall_cm=0,
            precipitation_hours=0 if offset % 2 else 1.5,
            wind_max_kmh=22,
            gust_max_kmh=35,
            wind_from=240,
            sunrise=f"{day.isoformat()}T06:55",
            sunset=f"{day.isoformat()}T18:20",
            daylight_seconds=41_100,
            hours=[
                HistoryHour(
                    time=f"{day.isoformat()}T15:00",
                    temperature_c=25 + offset,
                    feels_like_c=24 + offset,
                    precipitation_mm=0,
                    snowfall_cm=0,
                    code=2,
                    wind_kmh=18,
                    wind_from=230,
                    humidity=25,
                )
            ],
        )


class FixtureAlertBrowser:
    def browse(self, scope: str, value: str = "") -> AlertBrowserResult:
        area = value.upper() if scope == "state" else value or "Fixture region"
        source = {
            "nws": "Fixture National Weather Service",
            "state": "Fixture National Weather Service",
            "canada": "Fixture Environment and Climate Change Canada",
            "norway": "Fixture MET Norway",
            "country": "Fixture MeteoAlarm",
        }.get(scope, "Fixture weather alert source")
        return AlertBrowserResult(
            area=area,
            source=source,
            checked_at="2026-12-10T13:01:00Z",
            alerts=[
                WeatherAlert(
                    identifier="fixture-alert-1",
                    event="Severe Thunderstorm Warning",
                    severity="Severe",
                    urgency="Immediate",
                    headline="Severe thunderstorm warning until 4:30 PM MST.",
                    description="Fixture alert text.",
                    instruction="Move indoors to a sturdy building.",
                    area="Pima County",
                    source=source,
                )
            ],
        )

    def for_location(self, location: WeatherLocation) -> AlertBrowserResult:
        result = self.browse("nws")
        result.area = location.label
        return result

    def detail(self, result: AlertBrowserResult, alert: WeatherAlert) -> WeatherAlert:
        return alert


class FixtureExtrasProvider:
    def around(self, location, *, compact=False):
        if compact:
            return [
                "Current nearby conditions: dry",
                "Nearby: Rain, 25 miles northeast, moving toward you",
            ]
        return [
            "Dry here now.",
            "Rain 25 miles northeast, moving toward you.",
            "No rain or snow within about 50 miles in any other direction.",
            "Movement is judged from the wind at each place, so treat it as a rough guide.",
        ]

    def pollen(self, location, *, compact=False):
        return (
            ["Pollen levels", "alder low", "grass moderate"]
            if compact
            else "Pollen: alder low, grass moderate."
        )

    def marine(self, location, *, compact=False):
        if compact:
            return [
                "Marine conditions: unavailable",
                "The fixture point is inland.",
            ]
        return "Open-Meteo did not return marine data for this inland point."

    def nws_product(self, location, code):
        name = "Area Forecast Discussion" if code == "AFD" else "Hazardous Weather Outlook"
        return f"{name} from the National Weather Service office TWC.\n\nFixture product text."

    def latest_station(self, location, *, compact=False, metric=False, temperature_unit="F", wind_unit="mph"):
        source = "Observed at Tucson International Airport (KTUS) (National Weather Service). " + (
            "About 9.8 kilometers from the selected location. Station elevation 777 meters."
            if metric
            else "About 6.1 miles from the selected location. Station elevation 2,549 feet."
        )
        if compact:
            return (
                "Station: Tucson International Airport\nTemperature: 76 degrees Fahrenheit\n"
                "Condition: partly cloudy\nWind: southwest, 12 miles per hour\n"
                f"Source: {source}"
            )
        return (
            "Right now at Tucson International Airport: 76 degrees Fahrenheit, partly cloudy, "
            f"wind southwest 12 miles per hour.\n{source}"
        )

    def recent_rain(self, location, *, metric=False):
        amount = "1.1 millimeters" if metric else "0.04 inches"
        return [
            f"{location.label}.",
            (f"Gauge-informed NOAA MRMS estimate: about {amount} of liquid-equivalent "
            "precipitation in the 24 hours ending 5:00 AM Mountain time on December 28, 2026."),
            ("Radar-only NOAA MRMS estimate, hour ending 6:00 AM Mountain time on December 28, 2026: "
            "no measurable precipitation estimated."),
            ("Radar-only NOAA MRMS estimate, 24 hours ending 6:00 AM Mountain time on December 28, 2026: "
            f"{amount} of liquid-equivalent precipitation."),
            "Precipitation type is not available from these estimates; snowfall depth is unknown.",
            ("Sources: NOAA's gauge-informed estimate and NOAA radar estimates. "
            "Estimates, not forecasts."),
        ]

    def recent_rain_details(self, location, *, metric=False, end_hour=None):
        return [
            f"Resolved place: {location.label}",
            "Coordinate basis: Resolved place coordinate",
            f"Sampled coordinates: {location.latitude:.6f}, {location.longitude:.6f}",
            "Source: NOAA MRMS Multi-Sensor QPE 24-Hour Pass 2",
            "Gauge-informed raw value: 1.100000 millimeters",
            "Gauge-informed displayed value: " + ("1.1 millimeters" if metric else "0.04 inches"),
        ]

    def tropical_storms(self, location, *, compact=False):
        if compact:
            return ["Active tropical storms: none reported"]
        return "The National Hurricane Center lists no active tropical storms."

    def severe_outlook(self, location, *, compact=False):
        if compact:
            return [
                "Storm Prediction Center outlook",
                "Day 1: marginal risk of severe storms, level 1 of 5",
                "Day 2: no severe risk",
                "Day 3: no severe risk",
                "An outlook is not a warning.",
            ]
        return (
            "Storm Prediction Center outlook: Day 1 marginal risk, level 1 of 5. "
            "Day 2 no severe risk. Day 3 no severe risk. An outlook is not a warning."
        )

