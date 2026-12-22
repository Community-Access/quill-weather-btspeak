# Code Store Submission Guide

## Status

Version 0.1 was accepted and published in the BT Code Store. Version 0.2 is deployed to
the development BT Speak, passes the simulator and unit checks, and passed a remote compile
check. It is not yet verified through a full physical UI walkthrough or submitted to the
Code Store. Complete device testing and device-side packaging checks before submitting
0.2 from BT Code.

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
- `build/`;
- `dist/`;
- `__pycache__`;
- `.pytest_cache`;
- `.egg-info`;
- `.dist-info`;
- tests;
- logs and JSON traces.

The user guide and developer documentation remain source files in the downloaded project.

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
quill_weather-0.2.dist-info/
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
   - first-launch "What's New" appears once and Release Notes opens historical entries;
   - the exact Quill alert sound plays;
   - duplicate refreshes do not replay an alert;
   - help opens with H-Chord;
   - Provider Status states that closed-project monitoring is unavailable.
3. Verify no logs contain private data.
4. Run tests from the Windows development source or a non-Store device copy. The
   `-StoreSource` deployment intentionally excludes `tests/`.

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

For the current final wheel, the verified checks are:

- `wheel_layout=ok`;
- `forbidden=[]`;
- `privileged={}`;
- `undeclared=[]`;
- `unresolved=[]`;
- `unparsed={}`;
- `dependency_complete=True`;
- the managed-background request is present;
- tests, simulator profiles, and private JSON state are absent.

Those verified checks describe the accepted 0.1 wheel. The 0.2 wheel still needs the
device-side Code Store layout, dependency, privilege, and forbidden-file checks.

## Submit from the device

Use BT Code rather than a direct PC upload:

1. Open BT Code.
2. Choose My Projects.
3. Choose `quill-weather`.
4. Open Project Options.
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
tropical outlooks, source/freshness status, the Quill alert sound, and Test Alert. It runs
only while the app is open and is supplemental weather information, not guaranteed emergency
delivery.

## Suggested category

`Other` or `Utilities`, if Blazie recommends that category during review.

## Versioning

- Current local version: `0.2`
- Version 0.1 was accepted and published; 0.2 remains pending Code Store checks and submission.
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
