# Quill Weather Feature Comparison

## Scope

This table compares the Quill Weather 3.2.0 upstream source baseline with the native BT Speak
1.0 project. Windows-only surfaces are intentionally replaced or omitted rather than simulated.

| Feature | Quill Weather | BT Speak 1.0 | Notes |
| --- | --- | --- | --- |
| Current conditions | Yes | Yes | Open-Meteo |
| Hourly forecast | Yes | Yes | 1-48 hours |
| Daily/extended forecast | Yes | Yes | 1-10 days |
| Saved/default locations | Yes | Yes | Private BT project data |
| Browse saved locations | Yes | Yes | Direct reports and summaries; next/previous location chords |
| Contextual app help | Yes | Yes | H-Chord works in menus, forms, and report viewers |
| Current-location shortcut | Yes | Yes | Public-IP BTSpeak geolocation; no GPS claim |
| Location search | Yes | Yes | Worldwide OpenStreetMap/Nominatim search, Open-Meteo fallback, U.S. ZIP fallback, direct NWS zone/county codes, coordinates |
| Bundled country/city browser | Yes | Yes | Offline curated gazetteer; city list includes regional labels |
| U.S. NWS alerts | Yes | Yes | Point, forecast-zone/county, active-alert, station, and text products |
| Canada alerts | Yes | Yes | Environment and Climate Change Canada |
| MET Norway/MeteoAlarm alerts | Yes | Yes | Norway feed/point and MeteoAlarm country feeds; MeteoAlarm is explicitly country-wide |
| Regional alert browsing | Yes | Yes | NWS region/state, ECCC Canada, MET Norway, MeteoAlarm country |
| Independent alert-browser filters | Yes | Yes | Severity, hazard category, event, and text; defaults are saved separately from watch filters |
| Alert hazard summary | Yes | Yes | Per-event alert and area counts, earliest known expiry |
| Alert provider detail | Yes | Yes | CAP details where available; source, coverage, status, checked time |
| Direct coordinate search | Yes | Yes | Latitude/longitude input with bounds validation |
| Saved-location reorder | Yes | Yes | One position at a time; primary/default ID remains unchanged |
| Alert detail | Yes | Yes | Authoritative text and instructions |
| Alert sound | Yes | Yes | Exact existing Quill cue |
| Custom alert sound | Yes | No | Possible later file selection |
| Repeat count | Yes | Yes | 1-5 |
| Test Alert | Yes | Yes | No provider/state mutation |
| Alert deduplication | Yes | Yes | Persisted IDs |
| New alert speech/Braille request | Yes | Yes, in app | While project is open |
| Severity filtering | Yes | Yes | Minimum severity |
| Muted alert events | Yes | Yes | Comma-separated case-insensitive terms |
| Quiet-hours event behavior | Yes | No | Requested platform integration |
| Closed-project alert checks | Yes | No | Platform scheduler request included |
| Run at startup | Yes | No | Platform scheduler request |
| System notification | Yes | No | Platform notification request |
| Provider failure versus no data | Yes | Yes | Explicit states |
| Stale fallback | Yes | Yes | Labelled stale; alert browser retains prior result and original check time on refresh failure |
| Source attribution | Yes | Yes | Report, alert, and history credits |
| Reading age | Yes | Partial | Checked time is shown |
| Air quality | Yes | Yes | U.S. AQI and PM2.5 |
| UV | Yes | Yes | Index and daily detail |
| Sunrise/sunset | Yes | Yes | Current and daily report |
| Moon | Yes | Yes | Local synodic-month estimate |
| Past date history | Yes | Yes | 1940 through archive/recent providers |
| Same-date history | Yes | Yes | 1-85 years |
| Date-range history | Yes | Yes | Maximum 366 days |
| Pollen | Yes | Yes | Europe coverage |
| Marine conditions | Yes | Yes | Open-Meteo marine grid |
| Forecast discussion | Yes | Yes | NWS AFD |
| Hazardous Weather Outlook | Yes | Yes | NWS HWO when issued |
| Severe/tropical outlook | Yes | Yes | SPC and NHC |
| Weather around user | Yes | Yes | 40/80 km sampled directions; incomplete coverage is explicit |
| Warmer/colder than usual | Yes | Yes | Open-Meteo same-date history |
| Compact report style | Yes | Yes | Sentences or compact |
| Multiple/all locations report | Yes | Yes | Direct location entries plus the combined summary |
| Version-aware What's New | Yes | Yes | Shown once per installed version |
| Historical release notes | Yes | Yes | Available from the main menu |
| NOAA Weather Radio | Yes, integrated | No | Separate media product |
| AI weather chat | Yes | No | Outside the current BT Speak scope |
| Portable backup | Yes | Partial | Atomic JSON; no UI import/export |
| Windows tray | Yes | Not applicable | Windows only |
| Desktop GUI | Yes | Not in scope | Native BT UI is the product |

## What is implemented for 1.0

- all in-app forecast, alert, history, around-me, and storm-awareness features listed as
  supported above;
- ECCC alert parsing in addition to U.S. NWS alerts;
- on-demand regional alert browsing for the configured NWS, ECCC, MET Norway, and
  MeteoAlarm sources;
- independent severity, hazard-category, exact-event, and text filters with optional
  browser-only saved defaults; per-hazard alert and area summaries;
- stale regional and point-alert browser results that retain their original checked time;
- compact labeled output across current, forecast, history, alerts, and extra-weather views;
- saved-location reordering, duplicate notices, offline country/city browsing, postal search,
  direct NWS zone/county lookup, and direct coordinate search;
- native form controls and read-only viewers;
- exact Quill cue, deduplication, muted terms, severity, and repeat settings;
- a product-specific, packaged request for managed scheduler and notification APIs;
- version-aware first-launch notes and an in-app release history.

## What should not be copied

- Windows tray, task scheduling, registry, toast, or startup code;
- Quill's Wx controls and visual layout assumptions;
- direct imports from the Quill Windows application.

This comparison is a feature inventory, not a claim that Quill's Windows-only services or
background behavior are available on BT Speak. Location search and zone lookups use HTTPS
provider APIs; the bundled country/city picker itself works offline. Device testing and Code
Store verification must be completed separately.
