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
- [Test plan](./docs/TEST-PLAN.md)
- [Privacy and safety](./docs/PRIVACY-AND-SAFETY.md)
- [Technical architecture](./docs/ARCHITECTURE.md)
- [Code Store submission guide](./docs/CODE-STORE-SUBMISSION.md)
- [Platform background-work request](./docs/PLATFORM-BACKGROUND-REQUEST.md)
- [Background alert feasibility](./docs/BACKGROUND-FEASIBILITY.md)

## What works in 0.2

- browse saved locations individually or read all summaries;
- keep the current default location when adding additional cities;
- show version-specific "What's New" once after the first launch of each version;
- browse current and historical release notes from the main menu;
- search and save locations with Open-Meteo Geocoding;
- Open-Meteo current, hourly, daily, UV, sunrise, and sunset source data;
- saved current-location detection through BTSpeak geolocation (public IP, not GPS);
- U.S. National Weather Service active alert fetching;
- Environment and Climate Change Canada active alerts;
- alert list and authoritative alert-detail text;
- no-alert, unsupported, unavailable, and stale states;
- provider/source status;
- temperature/wind units;
- forecast lengths and alert severity filtering;
- muted alert names and configurable alert sound repeats;
- past-date, same-date, and bounded date-range weather history;
- Weather Around Me, NWS station observations, forecast discussion, and hazardous outlook;
- severe-storm and tropical-storm outlooks;
- pollen and marine conditions where provider coverage exists;
- warmer-or-colder-than-usual comparison from historical data;
- compact or sentence report style;
- atomic app-private JSON state under `host.app_data_path`;
- local fixture mode for deterministic Windows development;
- pytest unit coverage;
- `btsim` scenario coverage;
- the existing Quill Weather alert sound, bundled as a 0.9-second WAV under its MIT notice;
- configurable cue repetition and persisted alert-ID deduplication;
- a Test Alert action for sound, speech, Braille request, and full details.

Version 0.1 was accepted and published in the BT Code Store. Version 0.2 is prepared for
testing; physical-device verification and Code Store submission are still pending.

## Current limitations

This BT Code project does not include:

- always-on alerts when the app is closed;
- startup or boot services;
- system tray or Windows notifications;
- NOAA Weather Radio playback;
- MET Norway and MeteoAlarm alert providers;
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

`BTSIM_ACTIVE` selects the deterministic fixture provider. It is selected explicitly for simulation; the physical device uses the live Open-Meteo/NWS provider.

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
- the 0.2 application;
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
