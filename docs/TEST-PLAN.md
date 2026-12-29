# Quill Weather for BT Speak Test Plan

## Automated Windows and device-core tests

On the device's Store-source copy, `tests/` is intentionally absent. Run the pytest and
simulator tests from the Windows development source:

```powershell
C:\bt\.venv-btspeak\Scripts\pytest.exe C:\bt\btspeak-weather
C:\bt\.venv-btspeak\Scripts\btsim.exe test C:\bt\btspeak-weather `
  --scenario C:\bt\btspeak-weather\scenario.json
$profile = Join-Path $env:TEMP ("quill-weather-v10-" + [guid]::NewGuid())
C:\bt\.venv-btspeak\Scripts\btsim.exe test C:\bt\btspeak-weather `
  --scenario C:\bt\btspeak-weather\scenario.json --profile-dir $profile
C:\bt\.venv-btspeak\Scripts\btsim.exe test C:\bt\btspeak-weather `
  --scenario C:\bt\btspeak-weather\scenario-returning-launch.json --profile-dir $profile
```

The Windows simulator is not a sandbox and runs with the Windows user's permissions.
Passing simulator checks does not verify BT Speak sandboxing, Code Store acceptance, or
physical-device behavior.

Covered:

- current report parse;
- hourly/day parse;
- malformed NWS alert shape;
- cached Nominatim search, Open-Meteo fallback, and five-digit U.S. ZIP lookup;
- direct NWS forecast-zone/county lookup and zone-based alert requests;
- bundled country/city choices and zone-aware saved-location duplicate handling;
- current versus unavailable alerts;
- stale cache;
- settings/load behavior;
- report serialization;
- WAV channels/sample width/rate/duration;
- persisted alert-ID deduplication;
- native menu/view/form event sequence.
- new-version "What's New" display and same-version suppression across launches;
- current and historical release-note navigation;
- location menu browsing and preservation of the default when adding locations.
- natural-date, past-day, same-date, range, cache, and normal-temperature behavior;
- around-me movement geometry and speech text;
- pollen/marine parsing;
- ECCC GeoJSON containment and severity;
- regional NWS/ECCC/MET Norway/MeteoAlarm browsing, feed caching, stale labels, and
  preservation of prior checked time after failures;
- coordinate input bounds, saved-location reordering, and default-ID preservation;
- compact and sentence report output, including incomplete nearby-weather coverage and
  missing station wind;
- independent alert-browser severity, hazard-category, event, and text filters, saved
  defaults, and hazard summaries;
- CAP detail parsing, provider attribution, and unsafe-XML rejection;
- SPC outlook geometry and NWS product cleanup;
- muted alert-event filtering.

## On-device core smoke

When a 1.0 source copy is installed for device testing, use this project path:

```text
/home/pi/BTSpeak/bt-code/Projects/quill-weather
```

This path is a test target, not evidence that the current source is deployed. For a manual
provider smoke test on the device, open the installed project and exercise each surface. A
development copy that retains `tests/` can additionally run:

```text
cd /home/pi/BTSpeak/bt-code/Projects/quill-weather
.venv/bin/python -m pytest -q
```

Verify:

- Python 3.11.2;
- no copied Windows `.venv`;
- standard-library-only provider dependencies;
- live Open-Meteo search/current/day/hour;
- live NWS alert state.
- live ECCC point response for a Canadian test location;
- real history archive and recent routing;
- real AFD, HWO, station, SPC, NHC, and Open-Meteo extra responses.

## Physical UI matrix

### Main menu

- all shortcuts;
- first-launch "What's New" appears once per installed version;
- Release Notes opens current and historical entries;
- wrap and boundary behavior;
- Z-Chord/Escape;
- F10/M-Chord where relevant;
- parent focus restoration.

### Location flow

- add city;
- postal code;
- first saved location becomes the default;
- adding another location preserves the current default;
- selecting a location explicitly changes the default;
- no match;
- cancel;
- default;
- delete confirmation cancel and confirm.

### Report flow

- current result;
- long report viewer;
- hourly report;
- network failure;
- stale result;
- provider unsupported;
- no current observation.
- All Locations partial failure;
- direct saved-location report and the combined All Locations summary;
- Current Location result review;
- past-date, same-date, and range input.

### Alert flow

- active alert list;
- full details;
- no active alerts;
- duplicate active-alert ID;
- NWS unsupported;
- NWS unavailable;
- stale alert result.
- Canadian alert;
- muted alert event;
- severity floor.

### More Weather

- Weather Around Me with dry and wet directions;
- NWS station reading names the chosen station, its distance, and its elevation, and says
  when the reading is old or unavailable;
- Recent Rain in a wet place, a dry place (no measurable precipitation), and a place outside
  the contiguous U.S. (not available); every estimate line starts with its product;
- Recent Rain nearby CoCoRaHS gauges, including new snowfall and "not reported";
- Recent Rain Details with the latest window and the 7 AM window;
- AFD and HWO viewer;
- pollen coverage and unsupported-region text;
- marine no-data and valid-water responses;
- SPC three-day levels 0 through 5;
- NHC quiet and active results;
- warmer/colder-than-usual result and insufficient-history state.

### Alert sound flow

1. Set Alert Sound On and repeats to 2.
2. Use a fixture/new-ID run or a real alert when available.
3. Hear two identical copies of the original Quill cue, separated by a short silence.
4. Hear one concise immediate alert sentence.
5. Refresh again and verify the same alert ID does not replay.
6. Open Test Alert and verify sound/speech/details.
7. Set Alert Sound Off and use Test Alert.
8. Verify speech remains available with no cue.

### Settings

- move forward/back;
- invalid values;
- cancel no save;
- persisted restart;
- unit conversion;
- alert floor;
- sound enabled/repeats.
- muted term parsing;
- report field switches;
- history year bounds;
- sentence/compact mode;
- current-location cancellation.

### Managed background capability

In the current release, verify:

- Provider Status says closed-project monitoring is unavailable;
- no systemd unit or daemon is created;
- closing the project stops app-owned activity;
- the platform request document is included in the wheel.

### Exact cue regression

The shipped source cue must remain:

- `sounds/weather_alert.wav`;
- mono;
- 16-bit PCM;
- 22,050 Hz;
- 0.9 seconds.

When repeat count is greater than one, the repeated file must contain identical source PCM separated only by silence. Do not replace the cue with a generated tone without an explicit product decision and updated acceptance documents.

### Output matrix

- speech only;
- external Braille display where available;
- USB/Bluetooth audio routing;
- headphones and built-in speaker;
- quiet output;
- changed punctuation/voice settings.

## Release blockers

- failed provider reported as no alerts;
- stale alert reported as current;
- duplicate cue on ordinary refresh;
- Test Alert not visibly/audibly identified;
- cue continues after cancellation;
- sound replaces or conceals authoritative alert text;
- destructive action defaults Yes;
- app-owned data written into the project folder;
- secret or raw provider payload in logs;
- startup/background claims made for a BT Code project.
- provider-only “clear” wording for an unsupported international alert region;
- a history or storm result with no source attribution;
- a GPS claim for BTSpeak public-IP geolocation.

## Version 1.0.1 release status

- automated tests: `pytest` passes, including `tests/test_recent_rain_and_stations.py`;
  the time-zone wording tests need an IANA time-zone database and skip without one;
- `btsim check` passes and `scenario.json` (which now opens Latest Station Reading, Recent
  Rain, and Recent Rain Details) and `scenario-returning-launch.json` pass with a fresh
  simulator profile;
- the live NOAA MRMS, Planetary Computer, CoCoRaHS, and NWS station requests were checked
  from Windows for a Seattle test location;
- a physical BT Speak walkthrough of Recent Rain, Recent Rain Details, and Latest Station
  Reading, and the device-side Code Store checks, have not been run for 1.0.1.

## Version 1.0 release status

- verify dots 3-5-6 and dots 2-3-6 move through All Locations entries in both directions;
- the simulator scenario sends the corresponding Braille characters because its keyboard
  shim does not synthesize arbitrary chords;
- verify Enter opens the selected summary or saved location without changing the default;
- verify H-Chord opens Quill Weather help in menus, forms, and report viewers;
- H-Chord behavior in a report viewer requires physical-device verification; the simulator
  viewer does not implement app-specific help arguments;
- verify report content remains plain text and does not expose Markdown markers;

- complete the full physical BT Speak keyboard/speech/Braille/audio walkthrough;
- verify every rich feature in its real menu context;
- review unusual network or coverage responses encountered at the tester's location;
- confirm and upload from BT Code on the device.

The 1.0 weather code and nationwide alert fix were deployed to a BT Speak, where a live
nationwide alert request succeeded. The full UI walkthrough and device-side Code Store
checks above have not been verified. Record results only after running those checks.
