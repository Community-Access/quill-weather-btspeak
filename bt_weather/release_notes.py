from __future__ import annotations

RELEASE_NOTES: dict[str, tuple[str, ...]] = {
    "1.0.2": (
        "Latest Station Reading now gives the temperature in the scale you chose in Settings, Fahrenheit or Celsius, and the wind and gusts in your wind unit: miles per hour, kilometers per hour, knots or meters per second.",
    ),
    "1.0.1": (
        "New in More Weather: Recent Rain. For a place in the contiguous United States it tells you how much precipitation NOAA estimates fell in the last 24 hours, and lists up to three nearby CoCoRaHS volunteer rain gauges with what each one measured.",
        "Every Recent Rain line starts with the estimate it comes from, Gauge-informed NOAA MRMS estimate or Radar-only NOAA MRMS estimate, so one line heard on its own still says which it is.",
        "Recent Rain says liquid-equivalent precipitation, which is rain plus melted snow and ice, because it may not have been rain. A dry day is no measurable precipitation, and unavailable is used only when NOAA could not be reached or has no estimate for your spot.",
        "Volunteer gauges give new snowfall separately. Not reported never means it did not snow.",
        "Recent Rain Details lists the coordinates, products, valid times and raw values, and can show the 24 hours ending at midnight, 7 AM or 10 AM local time.",
        "Latest Station Reading now looks at up to four nearby National Weather Service stations and uses the one that best suits your place, weighing distance and height, with a reading from the last hour. It says which station measured, how far away it is and how high it is, and tells you when a reading is old.",
        "When no nearby station has a usable reading, you hear that current conditions are temporarily unavailable instead of an empty reading.",
    ),
    "1.0": (
        "Browse active alerts by U.S. region or state, across Canada, in Norway, by MeteoAlarm country, or for a searched place.",
        "Filter alert-browser results by severity, hazard category, event, and text; optionally save browser-only defaults, open provider details, and review source, coverage, status, and checked time.",
        "Use Hazard Summary to review alert counts, affected areas, and earliest known expiry; stale regional and point results retain their original checked time.",
        "MeteoAlarm results are country-wide, may be delayed, and retain the provider's official disclaimer and issuer attribution.",
        "Search worldwide by place, address, or postal code with credited OpenStreetMap/Nominatim results and Open-Meteo fallback; search U.S. ZIP codes and NWS zone/county codes, or browse bundled countries and cities offline.",
        "Enter latitude and longitude directly for place search. When coordinates have no country result, choose the alert provider and coverage explicitly.",
        "Get a duplicate notice rather than silently adding a saved location twice; a sole search result is saved without an unnecessary choice.",
        "Move saved locations one position at a time without changing which location is the default.",
        "Choose compact reports for current, hourly, daily, historical, alert, and additional-weather results.",
    ),
    "0.2": (
        "All Locations offers Read All Summaries and a direct entry for each saved city.",
        "Dots 3-5-6-Chord moves to the next entry; dots 2-3-6-Chord moves to the previous entry. Enter or Dot 8 opens it.",
        "Opening an individual location report does not change the default location.",
        "Adding another city preserves the existing default until you explicitly select another; the save result explains what changed.",
        "H-Chord opens detailed Quill Weather help in menus, forms, and report viewers. Weather reports remain plain text.",
        "What's New appears once after each app-version change. Release Notes keeps earlier versions available.",
    ),
    "0.1": (
        "Native BT Speak menus, forms, and report viewers with speech, optional Braille, and local help.",
        "Search and save locations, choose a default, read a combined All Locations report, and get current, hourly, and daily weather.",
        "Weather reports include available feels-like, humidity, wind, gust, cloud, pressure, UV, sun, moon, air-quality, and local-time details.",
        "Use public-network geolocation for a suggested location; it is not GPS.",
        "Read U.S. National Weather Service and Canadian Environment and Climate Change Canada alerts for supported areas, including official alert details.",
        "Distinguish no alerts, unsupported coverage, unavailable providers, and stale results; inspect provider and freshness status.",
        "Configure units, forecast lengths, alert severity, muted alert names, optional details, report style, and alert sound.",
        "Hear the bundled alert cue and announcement for newly encountered alerts, avoid repeat alerts on refresh, and test the sound and details.",
        "Review past dates, same dates across years, and date ranges; use Weather Around Me, NWS stations, forecast text, storm outlooks, pollen, marine, and historical comparisons where covered.",
        "Run as a foreground BT Code project; it does not check alerts while closed or start at boot.",
    ),
}


def release_versions() -> tuple[str, ...]:
    return tuple(RELEASE_NOTES)


def release_note_lines(version: str) -> list[str]:
    try:
        notes = RELEASE_NOTES[version]
    except KeyError as error:
        raise ValueError(f"Release notes are missing for version {version}.") from error
    return [f"Quill Weather {version}", "", *(f"- {note}" for note in notes)]
