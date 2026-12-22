# Quill Weather for BT Speak Release Notes

## 1.0 — Alert browsing and report parity

### New

- Browse alerts by U.S. region or state, Canada, Norway, MeteoAlarm country, or searched
  location.
- Filter browser results independently by severity, hazard category, specific event, and
  text; optionally save browser-only defaults, open provider details, and inspect source,
  coverage, status, and checked time. Hazard Summary groups alert and area counts and expiry.
- Show stale cached regional and point results distinctly while retaining their original
  checked times. MeteoAlarm results identify
  country-wide coverage and retain the provider delay disclaimer and issuer attribution.
- Search worldwide by place, address, or postal code with OpenStreetMap/Nominatim,
  Open-Meteo fallback, and U.S. ZIP fallback; search directly by latitude/longitude or NWS
  forecast-zone/county code. Browse bundled cities by country without contacting a geocoder.
  If a search result has no country, choose the alert provider and coverage explicitly.
- Notify the user when a search would duplicate an existing saved location, and add a sole
  search result without an unnecessary choice dialog.
- Move saved locations up or down without changing the default location.
- Use compact labeled output for current, hourly, daily, historical, alert, and extra-weather
  results.
- Retry oversized nationwide U.S. alert responses in bounded groups, reporting partial
  or unavailable results rather than treating a failed request as an all-clear.

### Distribution status

Version 1.0 is available as a GitHub source release. The nationwide alert fix was deployed
and checked on a BT Speak. A full physical-device UI walkthrough, Code Store checks, and
Code Store review remain separate from the GitHub release.

## 0.2 — Location navigation and help

### New

- All Locations offers Read All Summaries and a direct entry for each saved city.
- Dots 3-5-6-Chord moves to the next All Locations entry; dots 2-3-6-Chord moves to the
  previous entry. Press Enter or Dot 8 to open the selected report.
- Opening an individual location's report does not change the default location.
- H-Chord opens detailed Quill Weather help in menus, forms, and report viewers. Weather
  reports remain plain text.
- A version-specific "What's New" viewer appears once after the first launch of each version.
- Release Notes in the main menu provides access to current and historical release notes.

### Changed

- Adding a location after the first saved location preserves the current default. The first
  saved location remains the default until the user explicitly selects another.
- The save result explains whether the location became the default.

### Historical distribution note

This entry records the 0.2 feature set. It does not verify a current device deployment or
Code Store submission.

## 0.1 — Initial Native BT UI Release

### New

- Native BT Code project with a `main.py` entry point.
- Dynamic main menu designed for Braille and QWERTY operation.
- Native BT Speak menus, choices, forms, and report viewers with speech, optional Braille,
  and local project help.
- Open-Meteo place search and saved/default locations, including a combined All Locations
  report.
- Current conditions, hourly forecasts, and daily forecasts with temperature, feels-like
  values, humidity, wind, gusts, cloud cover, pressure, UV, sunrise/sunset, moon phase,
  air-quality, and local-time data when available.
- Public-network-location lookup through BTSpeak geolocation; this is not GPS.
- U.S. National Weather Service alerts and Canadian Environment and Climate Change Canada
  alerts for supported locations.
- An active-alert list and authoritative alert details, including area, severity, urgency,
  description, instructions, issue time, and expiry time.
- Clear no-alert, unsupported, unavailable, and stale-result states, plus provider/source
  status and checked time.
- Settings for temperature and wind units, forecast lengths, minimum alert severity,
  muted alert names, sound, sound repetitions, report style, and optional weather details.
- A bundled 0.9-second Quill Weather alert sound, configurable repetitions, persisted alert
  IDs to avoid repeat announcements on refresh, and Test Alert with sound and full details.
- Historical reports for a past date, the same date across years, and a bounded date range.
- Weather Around Me, NWS station readings, Forecast Discussion, Hazardous Weather Outlook,
  severe-storm and tropical-storm outlooks, pollen and marine conditions where covered,
  and warmer-or-colder-than-usual comparisons.
- App-private settings and weather state, and explicit status wording that alerts are not
  checked while the project is closed.
- A packaged request for a managed scheduler and accessible notification service; 0.1
  does not install a background service.

### Not yet included

- alert checking while the app is closed;
- starting with the BTSpeak;
- system notifications or toasts;
- system tray;
- background alert service;
- regional alert browsing beyond NWS and ECCC point alerts;
- in-app periodic monitoring while the project remains open;
- import/export UI for settings;
- NOAA Weather Radio playback;
- AI weather questions;
- feature customization system.

The platform request for background work is documented in
`PLATFORM-BACKGROUND-REQUEST.md`. Version 0.1 does not call a nonexistent API and does not
install a service.

### Deployment

The project is deployed as:

```text
/home/pi/BTSpeak/bt-code/Projects/quill-weather
```

It uses the BT Code sandbox and creates its own Linux `.venv` on the device.
