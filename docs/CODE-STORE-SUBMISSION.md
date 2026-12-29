# Code Store Submission Guide

## Status

The source version is 1.0.2. Latest Station Reading now follows the temperature and wind
unit settings. 1.0.1 added Recent Rain and representative NWS station selection
to the 1.0 code, whose nationwide alert fix was deployed to a BT Speak, where a live
nationwide alert request succeeded. On Windows, 1.0.2 passed the automated tests, `btsim
check`, both simulator scenarios, and a local wheel build and inspection. A full device UI
walkthrough, device-side packaging checks, and Code Store review remain separate from the
GitHub release.

The wheel must contain exactly:

- one top-level project folder;
- the project's `.dist-info` record;
- no loose `main.py` or other project files at the archive root.

## What is included

The package configuration includes:

- `main.py`;
- every `bt_weather` module;
- `README.md`;
- the complete `docs/` set;
- `help/quill-weather.md`;
- `sounds/weather_alert.wav`;
- sound README and MIT licence;
- `pyproject.toml`.

The package excludes:

- `.venv`;
- `.btsim`;
- `build/`;
- `dist/`;
- `__pycache__`;
- `.pyc` and other Python bytecode;
- `.pytest_cache`;
- `.egg-info`;
- `.dist-info`;
- tests;
- logs and JSON traces.

The user guide and developer documentation remain source files in the downloaded project.

## Sandbox and source-only boundary

BT Code projects run in the device's sandbox. This project uses network access for its
documented weather providers and stores settings, locations, reports, caches, and sound
variants only in `host.app_data_path("quill-weather-btspeak")`. It does not read the user's
private dotfiles, write system paths, request root, install system packages, create a
systemd unit, or start a service.

Ship reviewed Python source, help/docs, and the licensed WAV asset only. Do not submit
executables, native libraries, bytecode, a virtual environment, simulator profiles, build
output, logs, traces, or private app state. The store rejects compiled programs and systemd
units and checks that the wheel contains only one project folder and its record.

`btsim` is a development simulator, not a security boundary. Its checks and scenario tests
do not prove device sandbox enforcement or hardware behavior. Run the actual Code Store
checks on the intended BT Speak before submission.

## Why there is one project folder

BT Code installs wheels into a staging folder and refuses a wheel with loose files. A wheel with `main.py` at its root could overwrite another project's `main.py`. The required layout is:

```text
quill-weather/
    main.py
    pyproject.toml
    README.md
    bt_weather/
    docs/
    help/
    sounds/
quill_weather-1.0.2.dist-info/
```

The wheel record name uses underscores because Python packaging normalizes hyphens, while the Code Store moves the `quill-weather` project folder into the Projects directory.

## Pre-submission checklist

1. Open `quill-weather` on the device.
2. Confirm:
   - `main.py` starts;
   - Locations can add and select a place;
   - adding a later location preserves the current default;
   - Current Weather, Active Alerts, All Locations, Hourly Forecast, History, More Weather,
     Settings, and Test Alert work;
   - More Weather > Recent Rain, Recent Rain Details, and Latest Station Reading answer for a
     U.S. location and say "not available" outside the contiguous United States;
   - first-launch "What's New" appears once and Release Notes opens historical entries;
   - the exact Quill alert sound plays;
   - duplicate refreshes do not replay an alert;
   - help opens with H-Chord;
   - Provider Status states that closed-project monitoring is unavailable.
3. Verify no logs contain private data.
4. Run tests from the Windows development source or a non-Store device copy. The
   `-StoreSource` deployment intentionally excludes `tests/`.
   The Windows simulator runs with the Windows user's permissions; do not treat it as a
   sandbox test.

```powershell
C:\bt\.venv-btspeak\Scripts\pytest.exe C:\bt\btspeak-weather -q
C:\bt\.venv-btspeak\Scripts\btsim.exe test C:\bt\btspeak-weather `
  --scenario C:\bt\btspeak-weather\scenario.json
```

5. Build the wheel without uploading. On the current device, the builder is under the
   user's local bin directory:

```text
/home/pi/.local/bin/pyproject-build --wheel .
```

6. Inspect the wheel. It must hold one `quill-weather/` folder plus its `quill_weather-...dist-info/` record.
7. Run the device's Code Store checks through Send to Code Store.

The previously accepted 0.1 wheel reported these device-side checks. They are historical
results, not checks of the current 1.0.2 source:

- `wheel_layout=ok`;
- `forbidden=[]`;
- `privileged={}`;
- `undeclared=[]`;
- `unresolved=[]`;
- `unparsed={}`;
- `dependency_complete=True`;
- the managed-background request is present;
- tests, simulator profiles, and private JSON state are absent.

The current 1.0.2 source has not yet been checked by BT Code on a device. Do not treat older
wheel checks as verification of this version. A local Windows wheel build of 1.0.2
(`quill_weather-1.0.2-py3-none-any.whl`) contained exactly one `quill-weather/` folder and
`quill_weather-1.0.2.dist-info/`, with no tests, logs, traces, simulator profiles, private
state, or bytecode; that is a layout check, not a device-side Code Store check.

## Submit from the device

Use BT Code rather than a direct PC upload:

1. Open BT Code.
2. Choose My Projects.
3. Choose `quill-weather`.
4. In the project's main file list, press M-Chord to open the Project Menu. On older
   versions of BT Code, choose Project Options from the file list instead.
5. Choose Send to Code Store.
6. Confirm submission.
7. Enter the author name and support email address.
8. Confirm or revise the project description.
9. Choose the category. The current recommendation is `Other`.
10. Let BT Code check:
    - `main.py`;
    - privileged commands;
    - compiled files and systemd units;
    - undeclared or unresolved libraries;
    - wheel layout;
    - version availability.
11. Review the submission message.
12. Confirm upload.

BT Code adds the selected author email and category classifiers to `pyproject.toml`, chooses a free version, builds the wheel with `pyproject-build`, checks the wheel layout, then uploads through the store credentials it owns.

## Suggested store description

Quill Weather for BT Speak is an accessible native BT UI weather application. It includes
current conditions, hourly and extended forecasts, U.S. and Canadian alerts, saved and
current locations, historical weather, around-me conditions, pollen, marine, severe and
tropical outlooks, recent rain totals from NOAA and nearby volunteer gauges,
source/freshness status, the Quill alert sound, and Test Alert. It runs
only while the app is open and is supplemental weather information, not guaranteed emergency
delivery.

## Suggested category

`Other` or `Utilities`, if Blazie recommends that category during review.

## Versioning

- Current local version: `1.0.2`. The three-part form is deliberate: Python packaging reads
  `1.01` as `1.1`, so a two-part `1.01` would build a `quill_weather-1.1` wheel.
- Device-side checks and Code Store submission for 1.0.2 remain pending.
- BT Code asks the store for the next free version.
- Increment the version for every uploaded change, including documentation or sound-only changes.

## Important review notes

The project:

- has no third-party runtime dependencies;
- uses standard-library HTTP;
- contains no compiled program;
- contains no systemd service;
- makes no privileged call;
- stores app data in `host.app_data_path`;
- includes the alert cue and its MIT notice;
- explicitly states that a BT Code project cannot monitor while closed;
- includes `PLATFORM-BACKGROUND-REQUEST.md` for a future managed scheduler and notification
  service;
- installs no service and makes no unsupported background claim.

## Post-upload

Submission does not mean immediate publication. Blazie reviews the project first. After publication:

1. download the project on a clean/secondary profile;
2. confirm the source/docs/sound are present;
3. open help;
4. create a fresh app-data folder;
5. add a location;
6. test Current Weather, Active Alerts, History, More Weather, and Test Alert;
7. confirm alert sound, deduplication, cancellation, restart, and no-network behavior.
