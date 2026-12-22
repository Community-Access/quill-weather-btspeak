from __future__ import annotations

from copy import deepcopy

from bt_weather.history import HistoryProvider
from bt_weather.http import HttpError
from bt_weather.models import AlertStatus, ReportStatus, WeatherLocation, WeatherReport
from bt_weather.providers import WeatherProvider
from bt_weather.storage import WeatherStore


class WeatherService:
    def __init__(
        self,
        store: WeatherStore,
        provider: WeatherProvider,
        history_provider: HistoryProvider | None = None,
    ) -> None:
        self.store = store
        self.provider = provider
        self.history = history_provider or HistoryProvider(store.data_dir)
        self.locations, self.primary_id = self.store.load_locations()
        self.settings = self.store.load_settings()
        self.notified_alert_ids = self.store.load_notified_alert_ids()

    @property
    def primary(self) -> WeatherLocation | None:
        return next(
            (location for location in self.locations if location.identifier == self.primary_id),
            self.locations[0] if self.locations else None,
        )

    def add_location(
        self,
        location: WeatherLocation,
        *,
        make_primary: bool = False,
    ) -> WeatherLocation:
        existing = self.matching_location(location)
        if existing is not None:
            if make_primary:
                self.primary_id = existing.identifier
                self._save_locations()
            return existing

        identifier = self._next_identifier()
        saved = WeatherLocation(
            identifier=identifier,
            name=location.name,
            latitude=location.latitude,
            longitude=location.longitude,
            country_code=location.country_code,
            timezone=location.timezone,
            zone_id=location.zone_id,
        )
        self.locations.append(saved)
        if make_primary or not self.primary_id:
            self.primary_id = saved.identifier
        self._save_locations()
        return saved

    def matching_location(self, location: WeatherLocation) -> WeatherLocation | None:
        zone_id = location.zone_id.strip().upper()
        if zone_id:
            return next(
                (
                    saved
                    for saved in self.locations
                    if saved.zone_id.strip().upper() == zone_id
                ),
                None,
            )
        return next(
            (
                saved
                for saved in self.locations
                if not saved.zone_id
                and abs(saved.latitude - location.latitude) < 1e-5
                and abs(saved.longitude - location.longitude) < 1e-5
            ),
            None,
        )

    def remove_location(self, identifier: str) -> bool:
        before = len(self.locations)
        self.locations = [item for item in self.locations if item.identifier != identifier]
        if self.primary_id == identifier:
            self.primary_id = self.locations[0].identifier if self.locations else ""
        if len(self.locations) != before:
            self._save_locations()
            return True
        return False

    def set_primary(self, identifier: str) -> bool:
        if not any(item.identifier == identifier for item in self.locations):
            return False
        self.primary_id = identifier
        self._save_locations()
        return True

    def move_location(self, identifier: str, delta: int) -> bool:
        if delta not in {-1, 1}:
            raise ValueError("A saved location can move one position at a time.")
        index = next(
            (position for position, item in enumerate(self.locations) if item.identifier == identifier),
            None,
        )
        if index is None:
            return False
        target = index + delta
        if not 0 <= target < len(self.locations):
            return False
        self.locations.insert(target, self.locations.pop(index))
        self._save_locations()
        return True

    @property
    def seen_release_version(self) -> str:
        return self.store.load_seen_release_version()

    def mark_release_version_seen(self, version: str) -> None:
        self.store.save_seen_release_version(version)

    def search_locations(self, query: str):
        return self.provider.search_locations(query)

    def history_day(self, day):
        if self.primary is None:
            raise ValueError("Add a location before looking up weather history.")
        return self.history.past_day(self.primary, day)

    def history_same_date(self, month: int, day: int):
        if self.primary is None:
            raise ValueError("Add a location before looking up weather history.")
        return self.history.same_date(
            self.primary,
            month,
            day,
            self.settings.history_years,
        )

    def history_range(self, start, end):
        if self.primary is None:
            raise ValueError("Add a location before looking up weather history.")
        return self.history.date_range(self.primary, start, end)

    def refresh(self, location: WeatherLocation, *, force: bool = True) -> WeatherReport:
        try:
            report = self.provider.refresh(location)
        except HttpError as error:
            cached = self.store.load_report()
            if cached is not None and _same_location(cached.location, location):
                report = deepcopy(cached)
                report.report_evidence.status = ReportStatus.STALE
                report.report_evidence.note = str(error)
                if report.alert_evidence.status == AlertStatus.CURRENT:
                    report.alert_evidence.status = AlertStatus.STALE
                    report.alert_evidence.note = str(error)
                report.warnings.append(f"Using stale data: {error}")
                self._save_status(report)
                return report
            raise
        except Exception:
            cached = self.store.load_report()
            if cached is not None and _same_location(cached.location, location):
                report = deepcopy(cached)
                report.report_evidence.status = ReportStatus.STALE
                report.report_evidence.note = "The latest refresh failed."
                report.warnings.append("The latest refresh failed; using the last saved report.")
                self._save_status(report)
                return report
            raise

        self.store.save_report(report)
        self._save_status(report)
        return report

    def load_cached(self, location: WeatherLocation | None = None) -> WeatherReport | None:
        report = self.store.load_report()
        if report is None:
            return None
        if location is not None and not _same_location(report.location, location):
            return None
        return report

    def save_settings(self) -> None:
        self.store.save_settings(self.settings)

    def filtered_alerts(self, report: WeatherReport):
        ranks = {
            "extreme": 0,
            "severe": 1,
            "moderate": 2,
            "minor": 3,
        }
        floor = self.settings.severity_floor
        wanted = 4 if floor == "all" else ranks.get(floor, 4)
        muted = set(self.settings.muted_alert_events)
        return [
            alert
            for alert in report.alerts
            if ranks.get(alert.severity.lower(), 4) <= wanted
            and not any(term and term in alert.event.casefold() for term in muted)
        ]

    def unnotified_alerts(self, alerts):
        return [
            alert
            for alert in alerts
            if alert.identifier and alert.identifier not in self.notified_alert_ids
        ]

    def mark_alerts_notified(self, alerts) -> None:
        changed = False
        for alert in alerts:
            if alert.identifier and alert.identifier not in self.notified_alert_ids:
                self.notified_alert_ids.add(alert.identifier)
                changed = True
        if changed:
            self.store.save_notified_alert_ids(self.notified_alert_ids)

    def _save_locations(self) -> None:
        self.store.save_locations(self.locations, self.primary_id)

    def _next_identifier(self) -> str:
        used = {item.identifier for item in self.locations}
        number = 1
        while f"loc-{number}" in used:
            number += 1
        return f"loc-{number}"

    def _save_status(self, report: WeatherReport) -> None:
        self.store.save_provider_status(
            report_source=report.report_evidence.name,
            report_status=report.report_evidence.status.value,
            alert_source=report.alert_evidence.source,
            alert_status=report.alert_evidence.status.value,
            checked_at=report.report_evidence.checked_at,
            note=report.report_evidence.note or report.alert_evidence.note,
        )


def _same_location(left: WeatherLocation, right: WeatherLocation) -> bool:
    return (
        left.zone_id.strip().upper() == right.zone_id.strip().upper()
        and abs(left.latitude - right.latitude) < 1e-5
        and abs(left.longitude - right.longitude) < 1e-5
    )
