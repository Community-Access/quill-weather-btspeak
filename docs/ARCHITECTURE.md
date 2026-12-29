# Technical Architecture

## Runtime boundary

```text
main.py
  -> bt_weather.application
       -> WeatherStore
       -> OpenMeteoNwsProvider or FixtureWeatherProvider
       -> HistoryProvider and KeylessExtrasProvider
       -> WeatherService
       -> WeatherUI
       -> BTSpeak.dialogs, BTSpeak.host, BTSpeak.script
```

## Core modules

### `models.py`

Typed:

- location;
- current conditions;
- hourly and daily periods;
- normalized alert;
- report/evidence states.

### `providers.py`

Provider parsing and source access:

- Open-Meteo geocoding;
- Open-Meteo forecast;
- Open-Meteo air quality;
- NWS alerts;
- Environment Canada alert adapter;
- no UI imports.

### `alert_sources.py`

Region-specific alert adapters and GeoJSON point-in-shape logic. The app supports
Environment and Climate Change Canada in addition to the NWS source in `providers.py`.

### `history.py`, `date_query.py`, and `history_render.py`

Natural date parsing, archive/recent routing, permanent and expiring cache data, same-date
and range history, summaries, and source credits. The normal-temperature comparison uses
this path rather than duplicating historical-provider logic.

### `extras.py`

Keyless, on-demand data:

- Weather Around Me;
- pollen and marine conditions;
- NWS station, AFD, and HWO products;
- Recent Rain, delegated to `recent_rain.py`;
- SPC severe-storm geometry;
- NHC tropical storms.

### `storage.py`

Atomic persistence for:

- locations;
- settings;
- last report;
- provider status;
- notified alert IDs.
- last-seen app version for the one-time release notice.

### `release_notes.py`

Version-keyed release history used by both the startup "What's New" viewer and the main-menu
Release Notes browser.

### `service.py`

Orchestrates:

- provider refresh;
- cache/stale fallback;
- primary location;
- settings;
- alert filtering;
- notification dedupe;
- history orchestration;
- muted-event filtering.

### `render.py`

Pure text output:

- report order;
- alert failure wording;
- units;
- full alert details;
- source status;
- current and extended report fields;
- history-independent astronomy and source wording.

### `alert_sound.py`

WAV validation/repetition plus one BTSpeak playback call:

- the existing Quill Weather `weather_alert.wav`;
- 22.05 kHz mono 16-bit PCM;
- one cue or repeated copies of the same cue separated by silence;
- app-private cache only for repeat-count variants;
- `host.play_wav`.

### `ui_bt.py`

Native BT UI:

- dynamic menus;
- input/choice/form flows;
- viewers;
- confirmation;
- immediate alert speech;
- local help context.
- once-per-version "What's New" and historical Release Notes;
- direct saved-location navigation.

## Alert delivery sequence

1. Refresh report.
2. Require `AlertStatus.CURRENT`.
3. Apply user severity filter.
4. Remove IDs already persisted as notified.
5. Exclude muted event terms.
6. If sound enabled, generate/queue one WAV pattern.
7. Wait for the bounded cue duration on physical hardware.
8. Speak/Braille one concise new-alert statement with interruption.
9. Mark IDs notified.
10. Keep full alert details in the list/viewer.

The simulator skips the physical wait and records the sound and speech events.

## Test boundaries

- Provider parsers: unit and malformed fixtures.
- Storage: temp directories and damaged versions.
- Sound: validate WAV format, frames, and repeat duration.
- Deduplication: service restart with persisted IDs.
- UI: deterministic `btsim` menu/form/view sequence.
- Weather extras: parsers and geometry unit fixtures.
- International alerts: polygon containment, live-state, and severity fixtures.
- Device: real provider responses, physical cue, speech, Braille, keyboard, and audio route.

## Why not a Windows Quill fork

Quill Weather's `quill.core.weather` package influenced the separation of models, providers, persistence, rules, and rendering. Its Wx, tray, scheduled-task, and Windows platform layers are intentionally outside this project's runtime.

## Future managed background boundary

The project contains no background-service module because the installed BT Code 3.1 project
runtime does not expose one. `docs/PLATFORM-BACKGROUND-REQUEST.md` defines the scheduler and
notification API the app will adopt only after Blazie publishes it.

The intended integration remains a boundary, not a raw service:

```text
Quill Weather callback
    -> platform-owned sandboxed scheduler
    -> platform-owned speech/Braille notification coordinator
```

The callback will reuse this repository's provider, filter, and dedupe logic. A failed or
missing platform capability falls back to the existing foreground-only behavior and is
reported explicitly in Provider Status.
