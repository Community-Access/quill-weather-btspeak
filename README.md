# Quill Weather for BT Speak

This is an original native BT Speak port/integration project inspired by Quill Weather's architecture, requirements, tests, and provider behavior. It does not copy the Quill Windows Wx application or its tray/startup/background shell.

## Product model

The app uses **Option 2: native BT UI**:

- dynamic menus;
- choice lists;
- input and settings forms;
- full-text alert and forecast viewers;
- app-local help;
- speech and optional Braille through BTSpeak dialogs;
- no Desktop GUI dependency.

## Documentation

The complete BTSpeak-specific documentation is in [docs](./docs):

- [User guide](./docs/USER-GUIDE.md)
- [Release notes](./docs/RELEASE-NOTES.md)
- [Accessibility guide](./docs/ACCESSIBILITY.md)
- [Feature parity](./docs/FEATURE-PARITY.md)
- [1.0.1 change review](./docs/PARITY-1.0.1.md)
- [Test plan](./docs/TEST-PLAN.md)
- [Privacy and safety](./docs/PRIVACY-AND-SAFETY.md)
- [Technical architecture](./docs/ARCHITECTURE.md)
- [Code Store submission guide](./docs/CODE-STORE-SUBMISSION.md)
- [Platform background-work request](./docs/PLATFORM-BACKGROUND-REQUEST.md)
- [Background alert feasibility](./docs/BACKGROUND-FEASIBILITY.md)

## Features by release

The lists below separate the original feature set from the additions in 0.2, 1.0, and 1.0.1.

### 0.1 — Initial feature set

**Weather and locations**

- Search for places with Open-Meteo Geocoding, save them, and choose a default location.
- Read current conditions, hourly forecasts, daily forecasts, and an All Locations
  combined report.
- Read temperature, feels-like temperature, humidity, wind, gusts, cloud cover, pressure,
  UV, sunrise and sunset, moon phase, air quality, and local-time information when available.
- Use BTSpeak geolocation to suggest the device's location from its public network address;
  this is not GPS.

**Alerts and status**

- Fetch U.S. National Weather Service alerts and Canadian Environment and Climate Change
  Canada alerts for supported locations.
- Browse active alerts and read their authoritative headline, area, severity, urgency,
  description, instructions, issue time, and expiry time.
- Distinguish no active alerts from unsupported coverage, provider failure, and stale data.
- Inspect provider, source, result status, and last-checked time.
- Configure minimum alert severity, muted alert names, sound on or off, and alert-sound
  repetitions.
- Hear a new-alert cue and spoken/Braille announcement, with alert-ID deduplication to
  avoid repeating the same alert on refresh; use Test Alert to check the cue and details.

**History and additional weather**

- Review a past date, compare the same date across years, or request a bounded date range.
- Use Weather Around Me, nearby NWS station readings, Forecast Discussion, and Hazardous
  Weather Outlook.
- Check severe-storm and tropical-storm outlooks, pollen and marine conditions where
  provider coverage exists, and warmer-or-colder-than-usual historical comparisons.

**Controls and reports**

- Use native BT Speak menus, choices, forms, and text viewers with speech and optional
  Braille output, plus local app help.
- Choose Fahrenheit or Celsius, wind units, hourly and daily forecast lengths, optional
  weather details, and compact or sentence-style reports.
- Keep settings and weather state in atomic app-private JSON files. Use deterministic
  fixtures and `btsim` scenarios for Windows development and testing.

### 0.2 — Location navigation and help

- All Locations now offers Read All Summaries and a direct entry for each saved city.
- Move between those entries with dots 3-5-6-Chord for next and dots 2-3-6-Chord for
  previous; press Enter or Dot 8 to open the selected report.
- Opening an individual location's report does not make it the default.
- Adding another city preserves the existing default. The first saved city remains the
  default until the user explicitly selects another, and the save result explains whether
  the default changed.
- Press H-Chord for detailed Quill Weather help in menus, forms, and report viewers.
  Weather reports remain plain text; Markdown markers are not spoken as content.
- See version-specific What's New once after each app-version change, and browse current
  or earlier release notes from the main menu.

### 1.0 — Alert browsing and report parity

- Browse active alerts by U.S. region or state, Canada, Norway, MeteoAlarm country, or a
  searched place. Filter independent browser results by severity, hazard category, event,
  and text; optionally save browser-only filter defaults and open a hazard summary.
- Open provider alert details and review the source, coverage, status, and checked time.
  Regional and point-alert browser results retain their original checked time when shown as
  stale. MeteoAlarm results are country-wide and include the provider's delay disclaimer and
  issuer attribution.
- Search worldwide by place, address, and postal code with credited OpenStreetMap/Nominatim
  results and Open-Meteo fallback; search by coordinates, five-digit U.S. ZIP, or NWS
  forecast-zone/county code, or browse the bundled country/city gazetteer offline. If a
  coordinate result has no country, choose the alert provider and coverage explicitly.
- Get a duplicate notice instead of silently adding a saved location twice; a sole search
  result is saved without an unnecessary choice.
- Move a saved location up or down without changing the default location.
- Use compact labeled output consistently across current, hourly, daily, historical,
  alert, and additional-weather reports.

### 1.0.2 — Station readings in your units

- Latest Station Reading gives the temperature in your temperature unit (Fahrenheit or
  Celsius) and the wind and gusts in your wind unit (miles per hour, kilometers per hour,
  knots, or meters per second), like the rest of the app.

### 1.0.1 — Recent Rain and better station readings

- More Weather > Recent Rain gives NOAA's 24-hour precipitation estimates for a place in the
  contiguous United States, each line starting with "Gauge-informed NOAA MRMS estimate" or
  "Radar-only NOAA MRMS estimate", followed by up to three nearby CoCoRaHS volunteer gauges.
- Amounts are liquid-equivalent precipitation (rain plus melted snow and ice). A dry day is
  "no measurable precipitation"; "unavailable" is used only when NOAA could not answer.
  Volunteer gauges report new snowfall separately, and "not reported" never means none fell.
- Recent Rain Details lists coordinates, products, valid times, and raw values, and can show
  the 24 hours ending at midnight, 7 AM, or 10 AM local time.
- Latest Station Reading chooses among up to four nearby NWS stations by distance and height,
  prefers a reading from the last hour, and names the station, its distance, and its
  elevation. With no usable reading it says current conditions are temporarily unavailable.

Version 1.0.1 is a GitHub source release. It passed the automated tests and the simulator
scenario; a full physical-device walkthrough and Code Store review remain separate from the
GitHub release.

## Current limitations

This BT Code project does not include:

- always-on alerts when the app is closed;
- startup or boot services;
- system tray or Windows notifications;
- NOAA Weather Radio playback;
- in-app automatic monitoring while the project is open;
- AI weather questions;
- a Desktop GUI.

Background-at-boot behavior is a platform capability, not a package setting. A normal BT
Code project is sandboxed and cannot start a service when the device boots. The package
ships a concrete request for a managed scheduler and notification service in
[Platform background-work request](./docs/PLATFORM-BACKGROUND-REQUEST.md).

## Windows development

Use the BT-matched environment:

```powershell
C:\bt\activate-btspeak.ps1
```

Check and test:

```powershell
btsim check C:\bt\btspeak-weather
pytest C:\bt\btspeak-weather
btsim test C:\bt\btspeak-weather `
  --scenario C:\bt\btspeak-weather\scenario.json `
  --trace C:\bt\btspeak-weather-events.jsonl
```

`BTSIM_ACTIVE` selects the deterministic fixture providers. They are selected explicitly
for simulation; the physical device uses live Open-Meteo weather and the configured NWS,
ECCC, MET Norway, and MeteoAlarm alert sources.

`btsim` is a behavior simulator, not a security sandbox. It runs project code with the
Windows process user's permissions and cannot establish BT Speak sandbox or physical-device
behavior. Run the actual Code Store checks on the target device before submission.

## Deploy to the development BT Speak

The preferred loop is SSH/SFTP, not a copied Windows environment.

1. Edit on the Windows PC.
2. Synchronize source files to:

```text
/home/pi/BTSpeak/bt-code/Projects/quill-weather
```

3. For the release copy, run:

```powershell
C:\bt\deploy-btspeak-project.ps1 `
  -Project C:\bt\btspeak-weather `
  -Name quill-weather `
  -StoreSource
```

`-StoreSource` excludes tests and simulator profile data while retaining Help, docs, and
the alert sound. Omit it only for a development copy that intentionally needs tests on the
device.

4. Do not copy `.venv`, `__pycache__`, `.pytest_cache`, logs, or traces.
5. Open BT Code > My Projects > `quill-weather`.
6. Let BT Code create `.venv` and install the manifest.
7. Run `main.py`.
8. Read the project log over SSH or through View Log.
9. Repeat.

The built project has no third-party dependencies; Open-Meteo, geocoding, and NWS use Python's standard library. That reduces ARM64 package risk while preserving the provider boundary for a later `requests`-based implementation if needed.

## Deployment models

### BT Code project

Use this for:

- local testing;
- the 1.0.1 application;
- Code Store distribution;
- source-visible user projects;
- sandbox-safe UI/network/data behavior.

### Packaged App Store application

Use this only if a future release requires:

- startup or system services;
- unsandboxed device integration;
- packaged system commands;
- reviewed root installation.

A packaged app installs as a Debian package and does not have the BT Code sandbox. That is a higher-trust distribution model and requires human review.

## Source basis

The port was designed from:

- `/BTSpeak/devdocs/bt_code_projects.md`;
- `/BTSpeak/Python/BTSpeak/dialogs.py`;
- `/BTSpeak/Python/BTSpeak/host.py`;
- `/BTSpeak/Python/BTSpeak/script.py`;
- representative `/BTSpeak/Applications` launchers;
- the Quill Weather wx-free `quill.core.weather` model/provider architecture, used as a read-only source study;
- the Quill Weather `weather_alert.wav` asset, copied under the QUILL MIT licence;
- the live device's Beta 3.1 BT Code sandbox and project-help behavior.

Quill Weather remains in `C:\QUILL`; this port contains an independently implemented BT Code project and a licensed copy of its alert cue. No code or documentation in `C:\QUILL` is modified.

## Safety

Weather alerts are supplemental information, not a guaranteed emergency-delivery service. The app explicitly distinguishes:

- no active alerts;
- not covered;
- provider unavailable;
- stale cached result.

Those states must never be collapsed into one “clear” result.
