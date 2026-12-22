# Privacy, Data, and Safety

## Stored data

The application stores app-owned data in:

```text
host.app_data_path("quill-weather-btspeak")
```

Files can include:

- saved locations;
- units and forecast settings;
- the last weather report;
- provider status;
- notified alert IDs;
- the last-seen app version for the one-time "What's New" notice;
- parsed Norway and MeteoAlarm alert-feed entries, cache timestamps, and fetched CAP alert
  details;
- generated repeat-count variants of the bundled alert WAV, when the user selects more than one repetition.

This is BT Code private app data. Other Code Store projects should not see it.

## Network services

The app contacts:

- Open-Meteo geocoding;
- Open-Meteo forecast;
- Open-Meteo history, air quality, pollen, and marine services;
- National Weather Service point, alert, station, product, SPC, and NHC services for covered
  U.S. areas;
- Environment and Climate Change Canada alerts for covered Canadian areas;
- MET Norway alert feeds and point alerts for Norway;
- EUMETNET MeteoAlarm country feeds for the countries listed in Browse Alerts;
- BTSpeak geolocation for the public-IP current-location action.

The place name or postal/address query is sent to Open-Meteo geocoding. Location coordinates
are sent to weather and point-alert providers to request local data. The selected country
code is used in the MeteoAlarm feed URL. The alert browser caches provider results and
checked times in private app data; fetched CAP detail XML may contain official alert text.

No account, OAuth credential, email address, or user password is required for these providers.
Current Location is based on the public network address, is not GPS, and should be reviewed
before saving it.

`weather-release-state.json` records only the last-seen version number. It does not contain
location or provider data.

The current BT Code sandbox gives the project access to its own project folder, private
app-data folder, and network. This app stores durable state only under
`host.app_data_path("quill-weather-btspeak")`; it does not read user files or dotfiles,
write system paths, install dependencies at runtime, ask for administrator rights, or start
a systemd/background service. The BT Code sandbox is the device boundary; `btsim` runs as
the Windows user and is not a security sandbox.

## Logs

The application logs:

- stable location IDs;
- weather/alert operation failures;
- sound playback failures;
- high-level source state.

It should not log:

- tokens;
- raw provider payloads;
- clipboard contents;
- full private note/message bodies;
- unrelated home paths.

## Deduplication

Alert identifiers are stored so a normal refresh does not repeatedly play the same alert cue. The persisted file stores IDs only, not the full authoritative alert body.

The standard cue is a bundled copy of the Quill Weather `weather_alert.wav` asset under the QUILL MIT licence. A repeat-count variant is created in app-private data by concatenating the same cue with silence.

## Safety limitations

Quill Weather for BT Speak is supplemental information. It does not guarantee:

- delivery of every emergency alert;
- delivery while the app is closed;
- a background boot-time process;
- official agency certification;
- replacement for a dedicated weather radio or local emergency system.

The app distinguishes:

- no active alerts;
- provider does not cover the region;
- provider failure;
- stale result.

“No active alerts” is only stated after a current provider response.

## User control

The user can:

- disable the cue;
- choose repeat count;
- test the cue without network;
- choose alert severity;
- mute selected alert names;
- inspect provider status;
- inspect the closed-project monitoring limitation;
- delete saved locations.

## Platform background request

The package includes a request for a Blazie-owned scheduler and notification service. It does
not invoke an unsupported module, register systemd, request root, or install a daemon.
The app checks alerts only while the project is open.

## Future international data

Before adding a country-specific provider:

- record provider coverage;
- preserve official source wording;
- store attribution and licence requirements;
- test unsupported regions explicitly;
- never relabel a failed request as “clear.”
