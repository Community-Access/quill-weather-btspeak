from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

from bt_weather.alert_sources import ECCC_URL, parse_canadian_alerts
from bt_weather.http import (
    HttpError,
    HttpResponseTooLarge,
    get_bytes,
    get_json,
    query_url,
)
from bt_weather.models import WeatherAlert, WeatherLocation
from bt_weather.providers import parse_alerts
from bt_weather.storage import write_json_atomic

NWS_URL = "https://api.weather.gov/alerts/active"
METNO_BASE = "https://api.met.no/weatherapi/metalerts/2.0/"
METEOALARM_FEED = "https://feeds.meteoalarm.org/feeds/meteoalarm-legacy-atom-{slug}"
METEOALARM_CAP_BASE = "https://feeds.meteoalarm.org/api/v1/warnings/"
METEOALARM_COUNTRIES = {
    "AD": "Andorra",
    "AT": "Austria",
    "BA": "Bosnia and Herzegovina",
    "BE": "Belgium",
    "BG": "Bulgaria",
    "CH": "Switzerland",
    "CY": "Cyprus",
    "CZ": "Czechia",
    "DE": "Germany",
    "DK": "Denmark",
    "EE": "Estonia",
    "ES": "Spain",
    "FI": "Finland",
    "FR": "France",
    "GB": "United Kingdom",
    "GR": "Greece",
    "HR": "Croatia",
    "HU": "Hungary",
    "IE": "Ireland",
    "IL": "Israel",
    "IS": "Iceland",
    "IT": "Italy",
    "LT": "Lithuania",
    "LU": "Luxembourg",
    "LV": "Latvia",
    "MD": "Moldova",
    "ME": "Montenegro",
    "MK": "North Macedonia",
    "MT": "Malta",
    "NL": "Netherlands",
    "PL": "Poland",
    "PT": "Portugal",
    "RO": "Romania",
    "RS": "Serbia",
    "SE": "Sweden",
    "SI": "Slovenia",
    "SK": "Slovakia",
    "UA": "Ukraine",
}
_METEOALARM_SLUGS = {
    "AD": "andorra",
    "AT": "austria",
    "BA": "bosnia-herzegovina",
    "BE": "belgium",
    "BG": "bulgaria",
    "CH": "switzerland",
    "CY": "cyprus",
    "CZ": "czechia",
    "DE": "germany",
    "DK": "denmark",
    "EE": "estonia",
    "ES": "spain",
    "FI": "finland",
    "FR": "france",
    "GB": "united-kingdom",
    "GR": "greece",
    "HR": "croatia",
    "HU": "hungary",
    "IE": "ireland",
    "IL": "israel",
    "IS": "iceland",
    "IT": "italy",
    "LT": "lithuania",
    "LU": "luxembourg",
    "LV": "latvia",
    "MD": "moldova",
    "ME": "montenegro",
    "MK": "republic-of-north-macedonia",
    "MT": "malta",
    "NL": "netherlands",
    "PL": "poland",
    "PT": "portugal",
    "RO": "romania",
    "RS": "serbia",
    "SE": "sweden",
    "SI": "slovenia",
    "SK": "slovakia",
    "UA": "ukraine",
}
_METNO_CAP_BASE = f"{METNO_BASE}cap/"
_METNO_FEED_TTL = 10 * 60
_METEOALARM_FEED_TTL = 4 * 60
_MAX_PAGES = 10
_MAX_ALERTS = 1000
_NWS_SEVERITIES = ("Extreme", "Severe", "Moderate", "Minor", "Unknown")
_METEOALARM_DISCLAIMER = (
    "Time delays between this website and the www.meteoalarm.org website are possible. "
    "For the most up-to-date awareness information as published by the participating "
    "National Meteorological and Hydrological Services, please refer to www.meteoalarm.org."
)


@dataclass(slots=True)
class AlertBrowserResult:
    area: str
    source: str
    checked_at: str
    alerts: list[WeatherAlert] = field(default_factory=list)
    status: str = "current"
    note: str = ""
    detail_links: dict[str, str] = field(default_factory=dict)
    stale: bool = False


class AlertBrowser:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.cache_path = data_dir / "weather-alert-browser-cache.json"

    def browse(self, scope: str, value: str = "") -> AlertBrowserResult:
        key = _regional_cache_key(scope, value)
        try:
            result = self._browse(scope, value)
        except HttpError as error:
            cached = _cached_result(self.cache_path, key)
            if cached is None:
                raise
            return _stale_result(cached, error)
        _store_result(self.cache_path, key, result)
        return result

    def _browse(self, scope: str, value: str = "") -> AlertBrowserResult:
        if scope == "nws":
            return _nws_regional(value)
        if scope == "state":
            return _nws_regional(value)
        if scope == "canada":
            return _canada_regional()
        if scope == "norway":
            return _norway_regional(self.cache_path)
        if scope == "country":
            return _meteoalarm_regional(value, self.cache_path)
        raise ValueError("Choose a supported alert region.")

    def for_location(self, location: WeatherLocation) -> AlertBrowserResult:
        key = _location_cache_key(location)
        try:
            result = self._for_location(location)
        except HttpError as error:
            cached = _cached_result(self.cache_path, key)
            if cached is None:
                raise
            return _stale_result(cached, error)
        _store_result(self.cache_path, key, result)
        return result

    def _for_location(self, location: WeatherLocation) -> AlertBrowserResult:
        country = location.country_code.upper()
        if country in {"US", "USA"}:
            selector = (
                {"zone": location.zone_id.strip().upper()}
                if location.zone_id
                else {"point": f"{location.latitude:.4f},{location.longitude:.4f}"}
            )
            url = query_url(NWS_URL, selector)
            try:
                raw = get_json(url)
                alerts = _active(parse_alerts(raw))
            except HttpError as error:
                if error.status == 404:
                    return _result(
                        location.label,
                        "National Weather Service",
                        status="unsupported",
                        note="The National Weather Service does not cover this location.",
                    )
                raise
            return _result(location.label, "National Weather Service", alerts=alerts)
        if country == "CA":
            raw = get_json(_canada_point_url(location.latitude, location.longitude))
            alerts = parse_canadian_alerts(raw, location.latitude, location.longitude)
            return _result(
                location.label,
                "Environment and Climate Change Canada",
                alerts=_active(alerts),
            )
        if country == "NO":
            return _norway_location(location, self.cache_path)
        if country in _METEOALARM_SLUGS:
            result = _meteoalarm_regional(country, self.cache_path)
            result.area = location.label
            result.note = _join_notes(
                result.note,
                "These results cover the selected country, not only the searched location.",
            )
            return result
        return _result(
            location.label,
            "No configured alert source",
            status="unsupported",
            note="No configured weather-alert provider covers this location.",
        )

    def detail(self, result: AlertBrowserResult, alert: WeatherAlert) -> WeatherAlert:
        link = result.detail_links.get(alert.identifier)
        if not link:
            return alert
        base = _METNO_CAP_BASE if result.source == "MET Norway" else METEOALARM_CAP_BASE
        _validate_detail_url(link, base)
        cache = _load_cache(self.cache_path)
        key = f"cap:{link}"
        cached = cache.get(key)
        if isinstance(cached, str):
            body = cached
        else:
            body = get_bytes(
                link,
                accept="application/xml, text/xml",
                max_bytes=512_000,
            ).decode("utf-8", errors="replace")
            cache[key] = body
            _save_cache(self.cache_path, cache)
        detailed = parse_cap_alert(body, alert, result.source)
        if result.source == "MeteoAlarm":
            detailed.description = _append_notice(
                detailed.description,
                f"Source: {detailed.source or 'the national weather service'}, "
                "shown through MeteoAlarm (www.meteoalarm.org). "
                + _METEOALARM_DISCLAIMER,
            )
        return detailed


def country_choices() -> dict[str, str]:
    return {code: name for code, name in METEOALARM_COUNTRIES.items()}


_HAZARD_CATEGORIES = (
    "Tornado",
    "Severe thunderstorm",
    "Flash flood and flood",
    "Winter weather",
    "Heat and cold",
    "Wind",
    "Fire weather",
    "Hurricane and tropical",
    "Coastal and marine",
    "Air quality",
    "Other",
)
_HAZARD_KEYWORDS = (
    ("Tornado", ("tornado",)),
    ("Coastal and marine", ("coastal flood", "lakeshore flood")),
    ("Severe thunderstorm", ("thunderstorm",)),
    ("Flash flood and flood", ("flood",)),
    ("Winter weather", ("blizzard", "winter", "snow", "ice", "freezing")),
    ("Heat and cold", ("heat", "cold", "chill", "freeze", "frost", "arctic")),
    ("Fire weather", ("red flag", "fire")),
    (
        "Hurricane and tropical",
        ("hurricane", "tropical", "typhoon", "storm surge"),
    ),
    ("Wind", ("wind", "dust")),
    (
        "Coastal and marine",
        ("marine", "craft", "gale", "surf", "rip current", "beach", "tsunami", "seas"),
    ),
    ("Air quality", ("air quality", "smoke", "ash", "stagnation")),
    ("Flash flood and flood", ("rain",)),
)


def hazard_category(event: str) -> str:
    normalized = event.casefold()
    for category, terms in _HAZARD_KEYWORDS:
        if any(term in normalized for term in terms):
            return category
    return "Other"


def hazard_choices(
    alerts: list[WeatherAlert],
    saved_category: str = "",
) -> dict[str, str]:
    found = {hazard_category(alert.event) for alert in alerts}
    if saved_category in _HAZARD_CATEGORIES:
        found.add(saved_category)
    return {
        "": "Any hazard",
        **{
            category: category
            for category in _HAZARD_CATEGORIES
            if category in found
        },
    }


def event_choices(
    alerts: list[WeatherAlert],
    saved_event: str = "",
) -> dict[str, str]:
    events = sorted({alert.event.strip() for alert in alerts if alert.event.strip()}, key=str.casefold)
    if saved_event and saved_event not in events:
        events.insert(0, saved_event)
    return {"": "Any event", **{event: event for event in events}}


def filtered_alerts(
    alerts: list[WeatherAlert],
    *,
    text: str = "",
    hazard: str = "",
    category: str = "",
    event: str = "",
    severity: str = "",
) -> list[WeatherAlert]:
    terms = text.casefold().split()
    hazard_term = hazard.strip().casefold()
    category_term = category.strip().casefold()
    event_term = event.strip().casefold()
    severity_term = severity.strip().casefold()
    now = datetime.now(UTC)
    found = []
    for alert in alerts:
        if (expires := _parse_time(alert.expires)) is not None and expires <= now:
            continue
        actual_severity = alert.severity.strip().casefold() or "unknown"
        if severity_term and actual_severity != severity_term:
            continue
        if category_term and hazard_category(alert.event).casefold() != category_term:
            continue
        if hazard_term and hazard_term in {item.casefold() for item in _HAZARD_CATEGORIES}:
            if hazard_category(alert.event).casefold() != hazard_term:
                continue
        elif hazard_term and hazard_term not in alert.event.casefold():
            continue
        if event_term and alert.event.strip().casefold() != event_term:
            continue
        searchable = (
            f"{hazard_category(alert.event)} {alert.event} {alert.headline} {alert.area} "
            f"{alert.description} {alert.instruction} {alert.source}"
        ).casefold()
        if all(term in searchable for term in terms):
            found.append(alert)
    return sorted(found, key=lambda item: item.priority)


def hazard_digest(alerts: list[WeatherAlert]) -> list[str]:
    now = datetime.now(UTC)
    groups: dict[str, list[WeatherAlert]] = {}
    labels: dict[str, str] = {}
    for alert in alerts:
        if (expires := _parse_time(alert.expires)) is not None and expires <= now:
            continue
        label = alert.event.strip() or "Unspecified hazard"
        key = label.casefold()
        labels[key] = label
        groups.setdefault(key, []).append(alert)
    if not groups:
        return ["No active alerts to summarize."]
    lines: list[str] = []
    for key in sorted(groups, key=lambda item: (min(
        alert.priority for alert in groups[item]
    ), labels[item].casefold())):
        group = groups[key]
        areas = sorted(
            {
                area.strip()
                for alert in group
                for area in alert.area.split(";")
                if area.strip()
            },
            key=str.casefold,
        )
        expiries = [
            parsed
            for alert in group
            if (parsed := _parse_time(alert.expires)) is not None and parsed > now
        ]
        lines.append(f"{labels[key]}: {len(group)} alert{'s' if len(group) != 1 else ''}")
        area_line = f"Affected areas: {len(areas)}"
        if areas:
            shown = areas[:5]
            area_line += f" ({'; '.join(shown)}"
            if len(areas) > len(shown):
                area_line += f"; and {len(areas) - len(shown)} more"
            area_line += ")"
        lines.append(area_line)
        if expiries:
            earliest = min(expiries).astimezone().strftime("%B %d, %Y %I:%M %p")
            lines.append(f"Earliest known expiry: {earliest}")
        else:
            lines.append("Earliest known expiry: not provided")
    return lines


def _regional_cache_key(scope: str, value: str) -> str:
    normalized = value.strip().upper()
    if scope == "nws":
        normalized = "ALL"
    return f"result:regional:{scope}:{normalized}"


def _location_cache_key(location: WeatherLocation) -> str:
    place = location.zone_id.strip().upper() or (
        f"{location.latitude:.4f},{location.longitude:.4f}"
    )
    return f"result:place:{location.country_code.strip().upper()}:{place}"


def _store_result(path: Path, key: str, result: AlertBrowserResult) -> None:
    if result.stale or result.status == "stale" or result.status == "unsupported":
        return
    cache = _load_cache(path)
    cache[key] = {
        "area": result.area,
        "source": result.source,
        "checked_at": result.checked_at,
        "alerts": [asdict(alert) for alert in result.alerts],
        "status": result.status,
        "note": result.note,
        "detail_links": result.detail_links,
    }
    _save_cache(path, cache)


def _cached_result(path: Path, key: str) -> AlertBrowserResult | None:
    entry = _load_cache(path).get(key)
    if entry is None:
        return None
    if not isinstance(entry, dict) or not isinstance(entry.get("alerts"), list):
        raise TypeError("The saved alert result has an invalid format.")
    try:
        alerts = [
            WeatherAlert(**item)
            for item in entry["alerts"]
            if isinstance(item, dict)
        ]
        if len(alerts) != len(entry["alerts"]):
            raise TypeError("An alert record is not an object.")
        checked_at = str(entry["checked_at"])
        if not checked_at:
            raise ValueError("The saved check time is missing.")
        detail_links = entry.get("detail_links", {})
        if not isinstance(detail_links, dict):
            raise TypeError("Alert detail links are not an object.")
        return AlertBrowserResult(
            area=str(entry["area"]),
            source=str(entry["source"]),
            checked_at=checked_at,
            alerts=alerts,
            status=str(entry["status"]),
            note=str(entry.get("note", "")),
            detail_links={
                str(identifier): str(link)
                for identifier, link in detail_links.items()
                if isinstance(identifier, str) and isinstance(link, str)
            },
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("The saved alert result has an invalid format.") from error


def _stale_result(result: AlertBrowserResult, error: HttpError) -> AlertBrowserResult:
    result.status = "stale"
    result.stale = True
    result.note = _join_notes(
        result.note,
        f"The latest refresh failed ({error}); showing results checked at "
        f"{result.checked_at}.",
    )
    return result


def parse_cap_alert(
    content: str | bytes,
    summary: WeatherAlert,
    source: str,
) -> WeatherAlert:
    raw = content.decode("utf-8", errors="replace") if isinstance(content, bytes) else content
    if len(raw) > 2_000_000 or "<!doctype" in raw.casefold() or "<!entity" in raw.casefold():
        raise HttpError("The alert provider returned unsafe or oversized XML.", temporary=False)
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as error:
        raise HttpError("The alert provider returned invalid alert details.", temporary=False) from error
    info_nodes = [node for node in root if _local_name(node.tag) == "info"]
    info = next(
        (
            node
            for node in info_nodes
            if _child_text(node, "language").lower().startswith("en")
        ),
        info_nodes[0] if info_nodes else None,
    )
    if info is None:
        raise HttpError("The alert provider returned no readable alert details.", temporary=False)
    areas = [
        value
        for area in info
        if _local_name(area.tag) == "area"
        for value in [_child_text(area, "areaDesc")]
        if value
    ]
    return WeatherAlert(
        identifier=_child_text(root, "identifier") or summary.identifier,
        event=_child_text(info, "event") or summary.event,
        severity=_child_text(info, "severity") or summary.severity,
        urgency=_child_text(info, "urgency") or summary.urgency,
        headline=_child_text(info, "headline") or summary.headline,
        description=_child_text(info, "description"),
        instruction=_child_text(info, "instruction"),
        area="; ".join(areas) or summary.area,
        sent=_child_text(root, "sent") or summary.sent,
        expires=_child_text(info, "expires") or summary.expires,
        source=_child_text(info, "senderName") or source,
    )


def _nws_regional(area: str) -> AlertBrowserResult:
    region = area.strip().upper()
    if region and (len(region) != 2 or not region.isascii() or not region.isalpha()):
        raise ValueError("Enter a two-letter U.S. state or territory code, such as AZ.")
    query: dict[str, str] = {"status": "actual"}
    if region:
        query["area"] = region
    endpoint = query_url(NWS_URL, query)
    try:
        rows, note = _pages(endpoint, allowed_host="api.weather.gov")
    except HttpResponseTooLarge:
        if region:
            raise
        rows, note = _nws_partitioned()
    raw = {"features": rows}
    alerts = _active(parse_alerts(raw))
    return _result(region or "All U.S. National Weather Service areas", "National Weather Service", alerts, note)


def _nws_partitioned() -> tuple[list[dict], str]:
    features: list[dict] = []
    seen: set[str] = set()
    note = ""
    for severity in _NWS_SEVERITIES:
        query = {"status": "actual", "severity": severity}
        try:
            batches = [_pages(query_url(NWS_URL, query), allowed_host="api.weather.gov")]
        except HttpResponseTooLarge:
            try:
                batches = [
                    _pages(
                        query_url(NWS_URL, {**query, "region_type": region}),
                        allowed_host="api.weather.gov",
                    )
                    for region in ("land", "marine")
                ]
            except HttpResponseTooLarge as error:
                raise HttpError(
                    "Nationwide alerts are too large to retrieve safely. "
                    "Choose a U.S. state or territory instead.",
                    temporary=False,
                ) from error
        for rows, page_note in batches:
            note = _join_notes(note, page_note)
            for row in rows:
                identifier = row.get("id") or row["properties"].get("id")
                if isinstance(identifier, str) and identifier:
                    if identifier in seen:
                        continue
                    seen.add(identifier)
                features.append(row)
                if len(features) >= _MAX_ALERTS:
                    return features, _join_notes(
                        note, "The result was limited to the first 1,000 alerts."
                    )
    return features, note


def _pages(endpoint: str, *, allowed_host: str) -> tuple[list[dict], str]:
    url = endpoint
    seen: set[str] = set()
    features: list[dict] = []
    note = ""
    for _ in range(_MAX_PAGES):
        target = urlsplit(url)
        if (
            target.scheme != "https"
            or target.hostname != allowed_host
            or target.path not in {"/alerts/active", "/alerts"}
            or url in seen
        ):
            raise HttpError("The alert provider returned an unsafe pagination link.", temporary=False)
        seen.add(url)
        raw = get_json(url)
        if not isinstance(raw, dict) or not isinstance(raw.get("features"), list):
            raise HttpError("The alert provider returned invalid alert data.", temporary=False)
        rows = raw["features"]
        usable = [
            item for item in rows
            if isinstance(item, dict) and isinstance(item.get("properties"), dict)
        ]
        if len(usable) != len(rows):
            note = _join_notes(note, "Some alert records could not be read.")
        features.extend(usable)
        if len(features) >= _MAX_ALERTS:
            note = _join_notes(note, "The result was limited to the first 1,000 alerts.")
            return features[:_MAX_ALERTS], note
        next_link = _next_link(raw)
        if not next_link:
            return features, note
        next_url = urljoin(url, next_link)
        next_target = urlsplit(next_url)
        if (
            next_target.scheme != "https"
            or next_target.hostname != allowed_host
            or next_target.path not in {"/alerts/active", "/alerts"}
            or next_url in seen
        ):
            return features, _join_notes(note, "Some alert pages could not be checked.")
        url = next_url
    return features, _join_notes(note, "More alert pages are available; narrow the region.")


def _canada_regional() -> AlertBrowserResult:
    rows: list[dict] = []
    note = ""
    offset = 0
    for _ in range(_MAX_PAGES):
        raw = get_json(
            query_url(
                ECCC_URL,
                {
                    "f": "json",
                    "limit": 100,
                    "offset": offset,
                    "skipGeometry": "true",
                },
            )
        )
        features = raw.get("features") if isinstance(raw, dict) else None
        if not isinstance(features, list):
            raise HttpError("Environment Canada returned invalid alert data.", temporary=False)
        usable = [
            item for item in features
            if isinstance(item, dict) and isinstance(item.get("properties"), dict)
        ]
        if len(usable) != len(features):
            note = _join_notes(note, "Some alert records could not be read.")
        rows.extend(usable)
        if len(features) < 100:
            break
        offset += 100
    else:
        note = "The Canadian alert result reached its page limit; some alerts may be omitted."
    alerts = parse_canadian_alerts({"features": rows}, None, None)
    return _result("Canada", "Environment and Climate Change Canada", _active(alerts), note)


def _canada_point_url(latitude: float, longitude: float) -> str:
    half = 0.005
    bbox = (
        f"{longitude - half:.5f},{latitude - half:.5f},"
        f"{longitude + half:.5f},{latitude + half:.5f}"
    )
    return query_url(ECCC_URL, {"f": "json", "limit": 100, "bbox": bbox})


def _norway_regional(cache_path: Path) -> AlertBrowserResult:
    return _feed_result(
        "Norway",
        "MET Norway",
        f"{METNO_BASE}current.rss",
        "metno:country",
        _METNO_FEED_TTL,
        cache_path,
    )


def _norway_location(
    location: WeatherLocation,
    cache_path: Path,
) -> AlertBrowserResult:
    url = query_url(
        f"{METNO_BASE}current",
        {"lat": f"{location.latitude:.4f}", "lon": f"{location.longitude:.4f}"},
    )
    return _feed_result(
        location.label,
        "MET Norway",
        url,
        f"metno:point:{location.latitude:.4f},{location.longitude:.4f}",
        _METNO_FEED_TTL,
        cache_path,
    )


def _meteoalarm_regional(
    country: str,
    cache_path: Path,
) -> AlertBrowserResult:
    code = country.strip().upper()
    if code not in _METEOALARM_SLUGS:
        raise ValueError("Choose a country from the supported MeteoAlarm list.")
    return _feed_result(
        METEOALARM_COUNTRIES[code],
        "MeteoAlarm",
        METEOALARM_FEED.format(slug=_METEOALARM_SLUGS[code]),
        f"meteoalarm:{code}",
        _METEOALARM_FEED_TTL,
        cache_path,
    )


def _feed_result(
    area: str,
    source: str,
    url: str,
    cache_key: str,
    ttl: int,
    cache_path: Path,
) -> AlertBrowserResult:
    cache = _load_cache(cache_path)
    now = datetime.now(UTC)
    cached = cache.get(cache_key)
    stale = False
    if (
        isinstance(cached, dict)
        and isinstance(cached.get("rows"), list)
        and isinstance(cached.get("checked_at"), str)
    ):
        try:
            checked = datetime.fromisoformat(cached["checked_at"])
        except ValueError:
            checked = datetime.min.replace(tzinfo=UTC)
        if checked.tzinfo is None:
            checked = checked.replace(tzinfo=UTC)
        age = (now - checked).total_seconds()
        if 0 <= age < ttl:
            rows = cached["rows"]
            checked_at = cached["checked_at"]
        else:
            try:
                rows = _fetch_feed(url, source)
            except HttpError:
                rows = cached["rows"]
                stale = True
            if stale:
                checked_at = cached["checked_at"]
            else:
                checked_at = now.isoformat()
                cache[cache_key] = {"checked_at": checked_at, "rows": rows}
                _save_cache(cache_path, cache)
    else:
        rows = _fetch_feed(url, source)
        checked_at = now.isoformat()
        cache[cache_key] = {"checked_at": checked_at, "rows": rows}
        _save_cache(cache_path, cache)

    alerts: list[WeatherAlert] = []
    links: dict[str, str] = {}
    partial = False
    for row in rows[:_MAX_ALERTS]:
        alert = _feed_summary(row, source)
        if alert is None or not _active([alert]):
            if (
                row.get("status", "Actual").casefold() == "actual"
                and row.get("message_type", "Alert").casefold() != "cancel"
                and not row.get("identifier", "").strip()
            ):
                partial = True
            continue
        alerts.append(alert)
        link = row.get("cap", "") or row.get("link", "")
        if link:
            links[alert.identifier] = link
    note = ""
    if partial:
        note = "Some alert records could not be read."
    if stale:
        note = _join_notes(
            note,
            "The provider could not be refreshed; showing a stale cached alert feed.",
        )
    if source == "MeteoAlarm":
        note = _join_notes(
            note,
            "Coverage is country-wide; results are not location-specific. "
            "Source: EUMETNET - MeteoAlarm (www.meteoalarm.org). "
            + _METEOALARM_DISCLAIMER,
        )
    return AlertBrowserResult(
        area=area,
        source=source,
        checked_at=checked_at,
        alerts=sorted(alerts, key=lambda item: item.priority),
        status=(
            "stale"
            if stale
            else ("partial" if partial else ("current" if alerts else "empty"))
        ),
        note=note,
        detail_links=links,
        stale=stale,
    )


def _fetch_feed(url: str, source: str) -> list[dict[str, str]]:
    if source == "MET Norway":
        _validate_detail_url(url, METNO_BASE)
        accept = "application/rss+xml, application/xml, text/xml"
    else:
        _validate_detail_url(url, "https://feeds.meteoalarm.org/feeds/")
        accept = "application/atom+xml, application/xml, text/xml"
    body = get_bytes(url, accept=accept)
    root = _safe_xml(body)
    if source == "MET Norway":
        if _local_name(root.tag) not in {"rss", "feed"}:
            raise HttpError("MET Norway returned an unexpected alert feed.", temporary=False)
        rows = []
        for item in root.iter():
            if _local_name(item.tag) != "item":
                continue
            values = {_local_name(child.tag): (child.text or "").strip() for child in item}
            if values.get("guid") and values.get("link"):
                rows.append(
                    {
                        "identifier": values["guid"],
                        "link": values["link"],
                        "title": values.get("title", ""),
                        "event": values.get("event", ""),
                        "description": values.get("description", ""),
                        "severity": values.get("severity", ""),
                        "urgency": values.get("urgency", ""),
                        "areaDesc": values.get("areaDesc", ""),
                        "expires": values.get("expires", ""),
                        "sent": values.get("pubDate", ""),
                    }
                )
        return rows

    if _local_name(root.tag) != "feed":
        raise HttpError("MeteoAlarm returned an unexpected alert feed.", temporary=False)
    rows = []
    for entry in root.iter():
        if _local_name(entry.tag) != "entry":
            continue
        values: dict[str, str] = {}
        cap_link = ""
        for child in entry:
            tag = _local_name(child.tag)
            if tag == "link" and child.attrib.get("type") == "application/cap+xml":
                cap_link = child.attrib.get("href", "")
            elif tag == "geocode":
                for field_node in child:
                    if _local_name(field_node.tag) == "valueName" and (
                        field_node.text or ""
                    ).strip() == "EMMA_ID":
                        siblings = list(child)
                        for index, field_node in enumerate(siblings[:-1]):
                            if _local_name(field_node.tag) == "valueName" and (
                                field_node.text or ""
                            ).strip() == "EMMA_ID":
                                values["code"] = (siblings[index + 1].text or "").strip()
                                break
            elif child.text and tag not in values:
                values[tag] = child.text.strip()
        if cap_link and cap_link.startswith(METEOALARM_CAP_BASE) and values.get("code"):
            values["cap"] = cap_link
            values["identifier"] = values.get("id", cap_link) + ":" + values["code"]
            rows.append(values)
    return rows


def _feed_summary(row: dict[str, str], source: str) -> WeatherAlert | None:
    if row.get("status", "Actual").casefold() != "actual":
        return None
    if row.get("message_type", "Alert").casefold() == "cancel":
        return None
    identifier = row.get("identifier", "").strip()
    if not identifier:
        return None
    title = row.get("title", "") or "Weather alert"
    event = row.get("event", "").strip()
    if not event and source == "MET Norway":
        event = title.split(",", 1)[0].strip()
    return WeatherAlert(
        identifier=identifier,
        event=event or title or "Weather alert",
        severity=row.get("severity", ""),
        urgency=row.get("urgency", ""),
        headline=title,
        description=row.get("description", ""),
        area=row.get("areaDesc", ""),
        sent=row.get("sent", "") or row.get("updated", ""),
        expires=row.get("expires", ""),
        source=source,
    )


def _safe_xml(body: bytes) -> ElementTree.Element:
    if len(body) > 2_000_000:
        raise HttpError("The alert provider response is too large.", temporary=False)
    lowered = body.lower()
    if b"<!doctype" in lowered or b"<!entity" in lowered:
        raise HttpError("The alert provider returned unsafe XML.", temporary=False)
    try:
        return ElementTree.fromstring(body)
    except ElementTree.ParseError as error:
        raise HttpError("The alert provider returned invalid XML.", temporary=False) from error


def _validate_detail_url(url: str, prefix: str) -> None:
    parsed = urlsplit(url)
    expected = urlsplit(prefix)
    if (
        parsed.scheme != "https"
        or parsed.hostname != expected.hostname
        or not parsed.path.startswith(expected.path)
        or parsed.username
        or parsed.password
    ):
        raise HttpError("The alert provider returned an unsafe link.", temporary=False)


def _active(alerts: list[WeatherAlert]) -> list[WeatherAlert]:
    now = datetime.now(UTC)
    return [
        alert
        for alert in alerts
        if not (expires := _parse_time(alert.expires)) or expires > now
    ]


def _parse_time(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _result(
    area: str,
    source: str,
    alerts: list[WeatherAlert] | None = None,
    note: str = "",
    *,
    status: str | None = None,
) -> AlertBrowserResult:
    found = alerts or []
    return AlertBrowserResult(
        area=area,
        source=source,
        checked_at=datetime.now(UTC).isoformat(),
        alerts=sorted(found, key=lambda item: item.priority),
        status=status or ("partial" if note else ("current" if found else "empty")),
        note=note,
    )


def _next_link(raw: dict) -> str:
    pagination = raw.get("pagination")
    if isinstance(pagination, dict) and isinstance(pagination.get("next"), str):
        return pagination["next"]
    links = raw.get("links")
    if isinstance(links, list):
        for link in links:
            if (
                isinstance(link, dict)
                and link.get("rel") == "next"
                and isinstance(link.get("href"), str)
            ):
                return link["href"]
    return ""


def _load_cache(path: Path) -> dict:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("The alert browser cache could not be read safely.") from error
    if not isinstance(raw, dict):
        raise TypeError("The alert browser cache has an invalid format.")
    return raw


def _save_cache(path: Path, cache: dict) -> None:
    if len(cache) > 250:
        cache = dict(list(cache.items())[-250:])
    write_json_atomic(path, cache)


def _child_text(node: ElementTree.Element, name: str) -> str:
    return next(
        (
            (child.text or "").strip()
            for child in node
            if _local_name(child.tag) == name
        ),
        "",
    )


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _append_notice(text: str, notice: str) -> str:
    return f"{text}\n\n{notice}" if text else notice


def _join_notes(*notes: str) -> str:
    return " ".join(note for note in notes if note)
