# Quill Weather for BT Speak Release Notes

## 0.2 — Location browsing and release history

### New

- All Locations opens a menu with Read All Summaries and a direct entry for each saved city.
- Each saved location can be reviewed without changing the current default.
- A version-specific "What's New" viewer appears once after the first launch of each version.
- Release Notes in the main menu provides access to current and historical release notes.

### Changed

- The first saved location is still made the default automatically. Adding later locations
  now leaves the existing default unchanged.
- Saving a location reports whether it became the default.

### Distribution status

Version 0.1 was accepted and published in the BT Code Store. Version 0.2 is prepared for
device testing, but has not yet been verified on a physical BT Speak or submitted to the
Code Store.

## 0.1 — Initial Native BT UI Release

### New

- Native BT Code project with a `main.py` entry point.
- Dynamic main menu designed for Braille and QWERTY operation.
- Open-Meteo location search, current conditions, hourly forecast, and extended daily
  forecast.
- NWS alerts, station readings, Area Forecast Discussion, and Hazardous Weather Outlook for
  supported U.S. locations.
- Environment and Climate Change Canada alerts.
- Alert list with authoritative details.
- Saved/default locations.
- Atomic app-private JSON state.
- Current, stale, unavailable, and unsupported provider states.
- Celsius/Fahrenheit and multiple wind units.
- Hourly/day forecast length settings.
- Minimum alert severity filtering.
- Muted alert-event terms.
- The existing Quill Weather alert sound, bundled as WAV under its MIT notice.
- Configurable alert cue repetitions.
- Test Alert action with sound, speech/Braille request, and full test details.
- Persisted alert IDs so a repeated refresh does not replay the same cue.
- Local project help.
- Deterministic simulator fixtures and scenarios.
- Live on-device provider smoke test.
- Air quality, UV, sunrise/sunset, moon, and local-time data.
- Public-IP current-location lookup through BTSpeak geolocation.
- All Locations reporting.
- Past-day, same-date, and date-range historical weather.
- Weather Around Me, pollen, marine conditions, SPC severe outlook, NHC storms, and the
  warmer/colder-than-usual comparison.
- Packaged platform request for a managed scheduler and accessible notification service.
- Explicit Provider Status wording when closed-project monitoring is unavailable.

### Not yet included

- alert checking while the app is closed;
- starting with the BTSpeak;
- system notifications or toasts;
- system tray;
- background alert service;
- MET Norway and MeteoAlarm alert providers;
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
