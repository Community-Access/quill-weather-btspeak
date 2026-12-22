# Quill Weather for BT Speak User Guide

## What this app does

Quill Weather for BT Speak is a native BT Code application for:

- searching for a city or postal area;
- saving and selecting locations;
- reading current conditions;
- reading hourly and daily forecasts;
- reviewing active National Weather Service alerts in supported U.S. locations;
- reviewing Environment and Climate Change Canada alerts in supported Canadian locations;
- browsing active alerts by U.S. region/state, Canada, Norway, MeteoAlarm country, or searched
  location;
- hearing a distinct cue and spoken alert for a newly encountered alert while the app is open;
- choosing units and forecast lengths;
- comparing past dates, same dates across years, and date ranges;
- checking nearby precipitation, station observations, pollen, marine conditions, and storm
  outlooks;
- checking which provider result is current, unavailable, unsupported, or stale.

The app is designed for the Braille keyboard, attached QWERTY input, speech, and an external Braille display.

## Starting the app

Open:

```text
BT Code > My Projects > quill-weather
```

The main menu contains:

- Current Weather
- Active Alerts
- Hourly Forecast
- All Locations
- Weather History
- More Weather
- Locations
- Release Notes
- Settings
- Test Alert
- Provider Status

Press Enter or Dot 8 to activate the selected row. Press Z-Chord or Escape to leave the current menu level.
Press H-Chord anywhere in Quill Weather for detailed help about the app and its navigation.

## What's New and Release Notes

After installing a new version, the app opens that version's "What's New" viewer once. When
you close it, the app remembers the version in its private app data. It will not open again
until a newer version is installed. Choose Release Notes from the main menu at any time to
review the current or historical release notes.

## Add a location

1. Choose Locations.
2. Choose Add Location to search, or Browse Countries to use the bundled offline city list.
3. Search with a city, address, postal code, latitude/longitude, or a U.S. NWS forecast-zone
   or county code such as `MDZ013` or `MDC031`.
4. If several search results are returned, choose the intended place. A single result is
   saved directly. Browse Countries asks for a country and then a city.
5. The first saved place becomes the default automatically. Adding later places does not
   change the current default.

An already-saved place is identified instead of being added a second time. To change the
default, open Locations and select the saved place to use.

Location search first uses OpenStreetMap's Nominatim search, then falls back to Open-Meteo
when no place is found or Nominatim is unavailable. A five-digit U.S. ZIP can also use
Zippopotam.us when no matching U.S. postal result is returned. Searches are user-initiated,
rate-limited, and cached privately; the result identifies its location source. Nominatim
results credit OpenStreetMap contributors.

Choose Use Current Location to ask BTSpeak geolocation for a location. This is based on the
device's public network address, is cached, and is not GPS. Review the returned city before
using it as the default.

## All Locations

Choose All Locations to open a menu with Read All Summaries and one action for each saved
location. Read All Summaries preserves the combined report. Choose a location to read its
full weather summary directly; the selected location is not made the default.

In the All Locations menu, dots 3-5-6-Chord selects the next entry and dots 2-3-6-Chord
selects the previous entry. The list wraps at either end. Press Enter or Dot 8 to open the
selected summary or location. H-Chord opens Quill Weather help from the menu and from report
viewers; the weather output itself is plain text, not spoken Markdown.

## Current Weather

Choose Current Weather.

The report is arranged in a stable spoken order:

1. location;
2. active-alert state;
3. each alert headline;
4. current temperature and condition;
5. feels-like value;
6. humidity;
7. wind and gusts;
8. cloud cover and pressure;
9. daily forecast;
10. optional UV, sun, moon, air quality, and local-time fields;
11. provider result and checked time.

When a result is stale, the report says so and names the refresh failure.

## Active Alerts

Choose Active Alerts.

- If the provider answers with no active alerts, the app says that clearly.
- If the NWS does not cover the location, the app says alerts are unsupported for that location.
- Canadian points use Environment and Climate Change Canada.
- Other international locations are not mislabeled as clear when no alert adapter covers
  them.
- If the provider cannot be reached, the app says alerts could not be checked.
- If only an older result exists, the app identifies it as stale.

Select an alert and press Enter to read:

- event;
- official headline;
- area;
- severity and urgency;
- description;
- instructions;
- issue and expiry time;
- source.

The source's authoritative wording is preserved.

## Browse Alerts

Choose Browse Alerts for on-demand regional results:

- all U.S. NWS regions or a selected U.S. state/territory;
- Canada through Environment and Climate Change Canada;
- Norway through MET Norway;
- a country-wide MeteoAlarm feed;
- a searched location, using the available point provider or country feed.

Browser filters for severity, hazard category, specific event, and text are independent from
saved alert-watch settings. Choose Hazard Summary to hear per-event alert counts, affected
areas, and the earliest known expiry. Use Save these browser-filter defaults to remember the
filter choices separately from alert monitoring settings. Select an alert to open provider
details where available. Results identify the provider, coverage, status, and checked time.
Previously checked regional and point results are labeled stale and retain their original
checked time if refresh fails. MeteoAlarm alerts cover the selected country, may be delayed,
and include the provider's disclaimer and national issuer attribution; they are not
location-specific.

If a nationwide NWS response is too large, the app retries in smaller severity groups,
and, if needed, land and marine groups. Results are marked partial if the 1,000-alert
limit or another documented limit is reached. If a group cannot be retrieved safely,
choose a state or territory instead; a previously cached result may be shown as stale.

## Alert sound and announcement

The app plays the existing Quill Weather alert cue for a newly encountered alert while the app is open. The bundled WAV is 0.9 seconds, mono 16-bit PCM, and is played through BTSpeak's `host.play_wav` path. More than one repetition concatenates the same cue with a short silence; it does not replace or synthesize a different sound.

After the cue:

- an urgent concise line is spoken immediately;
- Braille output is requested through `say_brl`;
- the app remembers the alert ID so an ordinary refresh does not replay the same cue;
- the user can still open the full alert details.

The cue only runs for a current alert result. A stale or failed provider result is not announced as if it were newly issued.

### Alert sound settings

Open Settings to choose:

- Play a sound for new alerts: On or Off
- Alert sound repetitions: 1 through 5
- Mute alert names, separated by commas

Turning the sound off does not disable alert display or spoken alert text.

### Test Alert

Choose Test Alert to exercise:

1. the selected sound setting;
2. the configured repeat count;
3. immediate spoken and Braille alert output;
4. the full alert-detail viewer.

The test alert:

- makes no network request;
- does not acknowledge a real alert;
- does not change notification history;
- clearly says it is a test.

## Hourly Forecast

Choose Hourly Forecast to read one row per hour. The number of hours is controlled by Settings.

Each row contains:

- local forecast time;
- temperature;
- condition;
- precipitation chance when present.

## Weather History

Weather History supports:

- a natural past-date phrase such as `yesterday` or `3 months ago`;
- a month and day compared across previous years;
- a bounded date range of at most 366 days.

Reports identify historical reanalysis and cache/source status. History is not a substitute
for station-certified climate records.

## More Weather

More Weather contains the on-demand sources:

- Weather Around Me: sampled precipitation in cardinal and intercardinal directions;
- Latest Station Reading: a nearby NWS station;
- Forecast Discussion and Hazardous Weather Outlook: the local NWS forecasters' text;
- Pollen: covered European locations;
- Marine Conditions: the Open-Meteo marine grid;
- Tropical Storms: the National Hurricane Center;
- Severe Storm Outlook: the Storm Prediction Center;
- Warmer or Colder than Usual: a comparison with previous years on the same date.

These commands answer with coverage limitations when a provider does not serve the place.

## Locations

The Locations menu lets you:

- add a location;
- select a saved location to make it default;
- delete a saved location;
- see which location is default.

Deletion requires confirmation and defaults to No.

With a saved place selected in Locations, dots 3-5-6-Chord moves it down one position and
dots 2-3-6-Chord moves it up. Reordering does not change the default location.

## Settings

Settings include:

- temperature unit: Fahrenheit or Celsius;
- wind unit: miles per hour, kilometers per hour, knots, or meters per second;
- hourly forecast hours: 1 through 48;
- daily forecast days: 1 through 10;
- minimum alert severity;
- play a sound for new alerts;
- alert sound repetitions.
- muted alert terms;
- same-date history years;
- sentences or compact report style;
- UV, sun, moon, air-quality, and local-time fields.

Values are validated before they are saved. Canceling leaves the previous settings unchanged.

## Provider Status

Choose Provider Status to inspect:

- weather provider;
- alert provider;
- current, stale, unavailable, or unsupported result;
- last checked time;
- provider-specific note;
- whether a cached fallback was used.
- the fact that closed-project background checks are not currently available;
- the packaged platform request for a managed scheduler and accessible notifications;
- confirmation that the project has not installed a service.

## Cancelling

Press Z-Chord or Escape to leave:

- a menu;
- a location search;
- the settings form;
- an alert viewer;
- a weather report.

Whole-form cancellation does not save settings. Destructive confirmation defaults to No.

## Safety note

This BT Code application is supplemental weather information. It is not a guaranteed emergency-delivery system. The app can only check and announce alerts while it is open. It cannot start itself at boot or keep a background scheduler under the BT Code sandbox.

Do not use it as a replacement for official emergency alerts, public broadcasts, local authorities, or a dedicated weather receiver.

## Troubleshooting

### The location search returns no matches

Try:

- just the city name;
- the postal code;
- the city and region without punctuation;
- confirming the device has network access.

### Alerts say “not available”

The app uses NWS alerts for covered U.S. areas and Environment Canada for
covered Canadian areas. Other countries are reported as unsupported rather than clear.

### Alerts could not be checked

Check network availability and try again. Open Provider Status to inspect the result. A previous stale report, if available, is labelled as stale.

### No alert sound

Check:

1. Settings > Play a sound for new alerts.
2. The alert has not already been delivered in a previous app session.
3. The alert is current and passes the severity setting.
4. The device audio route and volume.
5. Test Alert, which does not depend on provider state.

### Weather loads but alerts are different

The weather and alert data use different official/service endpoints. One can succeed while the other is unavailable. Provider Status separates their states.
