# Quill Weather 3.2.1 to 3.2.4 build 3: what applies to BT Speak 1.0.1

## Scope

BT Speak 1.0 (released 2026-12-22) matched Quill Weather for Windows 3.2.0, including the
nationwide alert fix. This review covers every change to Windows Quill Weather since then:
3.2.0 build 2, 3.2.1, 3.2.2, 3.2.3, and 3.2.4 builds 1 to 3. It was built from the Windows
Weather changelog, the What's New pages, the 3.2.x sign-off sheets, and the commit history of
`quill/core/weather`, `quill/apps/weather*`, and `standalone/weather` since 2026-12-15.

Each change is one of:

- **Applied**: BT Speak has the feature or its data path, and 1.0.1 ports the change. Logic and
  wording were ported; no Windows UI code was copied.
- **Already present**: BT Speak 1.0 already behaves this way.
- **Not applicable**: the change is about something BT Speak does not have, usually a Windows
  shell surface.

## Summary

- Applied: 12
- Already present: 5
- Not applicable: 21

## Applied in 1.0.1

| Windows change | Windows version and commit | BT Speak 1.0.1 |
| --- | --- | --- |
| Recent Rain: NOAA MRMS gauge-informed 24-hour (Pass 2) estimate preferred, radar-only fallback labeled, time mismatches and missing values labeled | 3.2.1, de2c1f3c4 | New More Weather > Recent Rain (`bt_weather/recent_rain.py`). BT had no Recent Rain in 1.0; the owner asked for every relevant change, and Recent Rain is most of 3.2.1 to 3.2.4 |
| Recent Rain summary leads with the place, amount, 24-hour window, and local ending time | 3.2.1, de2c1f3c4 | Same order and wording |
| Rain Details: coordinates, source, product, raster or item ID, valid times, raw units; 7 a.m. local window | 3.2.1, de2c1f3c4 | More Weather > Recent Rain Details; a BT choice list offers the latest window or 12 AM, 7 AM, or 10 AM local, as the Windows window-end choice does. Copy Rain Details is not ported: the BT text viewer is the reading surface |
| Nearby CoCoRaHS volunteer gauges, up to three within about 25 miles, state-level request only | 3.2.1, e34b085cb and a05242029 | Ported; the state comes from the saved zone code or the place name, so coordinates are never sent to CoCoRaHS |
| Recent Rain three outcomes: an amount, a covered zero, or unavailable with the reason; null or negative pixel is no coverage, never zero | 3.2.2, d561d78e2 | Ported. The reason wording says "Try Recent Rain again from More Weather" where Windows says "Refresh (F5)" |
| Radar-only MRMS pixels are millimeters, not inches | 3.2.2, d561d78e2 | Ported; a test checks 6.8 reads as about 0.27 inches |
| Summary and details come from one fetch; a failing CoCoRaHS feed cannot sink the NOAA answer | 3.2.2, d561d78e2 | Each view does one NOAA fetch; a CoCoRaHS failure is its own "temporarily unavailable" line |
| CoCoRaHS gauge list ends with its source line | 3.2.3, a13e6aaa4 | "Source: CoCoRaHS, the Community Collaborative Rain, Hail and Snow Network (volunteer observers)." |
| Liquid-equivalent precipitation wording; "no measurable precipitation"; "Precipitation type is not available from these estimates; snowfall depth is unknown." | 3.2.4, 670df571a | Ported |
| CoCoRaHS gives new snowfall depth and snow water equivalent separately; "zero (observer reported no new snowfall)" versus "not reported"; heading "Nearby volunteer precipitation gauges (CoCoRaHS)"; full observation date | 3.2.4, 670df571a | Ported |
| Representative NWS station: up to four stations weighed by distance and elevation difference, a reading from the last hour preferred, readings never mixed; source line names station, distance, elevation, and an old reading; "Current conditions are temporarily unavailable: no usable station observation." | 3.2.4, 670df571a and 7a046fb07 | Ported to Latest Station Reading (`bt_weather/stations.py`). Windows uses NWS stations for Current conditions; BT Current Weather comes from the Open-Meteo model, so the change applies only to the BT station view. The place's terrain height comes from the Open-Meteo elevation service, because BT has no NWS-plus-Open-Meteo report to reuse it from |
| Every Recent Rain estimate line starts with "Gauge-informed NOAA MRMS estimate" or "Radar-only NOAA MRMS estimate", including unavailable and nearest-window lines; Rain Details labels gauge-informed values the same way | 3.2.4 build 3, 07f2ac608 and 3abf36395 | Ported; a test asserts the rule for every estimate line |

## Already present in BT Speak 1.0

| Windows change | Windows version and commit | Why nothing changes |
| --- | --- | --- |
| Nationwide NWS alerts stay usable when a response is too large | 3.2.0, 5dda89313 | BT 1.0 shipped its own bounded retry (bf60fc5) |
| The report's source line names every source whose figures are shown | 3.2.2, d561d78e2 | A BT report has one weather provider and one alert provider, and names each on its own line; Severe Storm Outlook, Tropical Storms, and history name their own sources |
| What's New opens this version's notes; a changelog of every version beside it | 3.2.4, 1a3907669 and e0319c41d | BT shows What's New once per version and keeps every version in Release Notes, inside the app |
| Each app reports its own installed version | 3.2.0 build 2 era, f4a5938ce | BT reports `bt_weather.__version__`, the only copy it has |
| Station name in the reading | 3.0.1 onward | BT already named the station; 1.0.1 adds its identifier, distance, and height |

## Not applicable to BT Speak

| Windows change | Windows version and commit | Why |
| --- | --- | --- |
| "Out of window IDs" after a long session (tray menu IDs released) | 3.2.0 build 2, c5cb995c3 | No tray or wx menus |
| Opens again after an update brings a newer QuillVille Runtime | 3.2.0 build 2 | No Windows updater or runtime |
| Next hour speaks in clock times | 3.2.3, a13e6aaa4 | BT has no next-hour (15-minute) forecast view. Adding one is a new feature for a later release |
| About recommends QuillVille | 3.2.1, 9205bc247 | No QuillVille on BT Speak |
| AI task notifications | 3.2.1, eacaa1694 | No AI features on BT Speak |
| Updates wait for unfinished AI work | 3.2.1 | No AI features or self-updater |
| Get Help from Support reports the speech route | 3.2.1 | BT Speak speech is owned by the device; there is no support report |
| Back Up and Restore Family Settings | 3.2.4, 6385519e3 | Windows family backup; BT keeps app-private JSON |
| About 2,400 files instead of about 12,000; old files removed on update | 3.2.4, b40677732 | Windows installer and portable packaging |
| Installer components page, desktop icon, "Launch now", runtime row | 3.2.4 builds 2 and 3, f182b6286 and 6d58a9d55 | Windows installer |
| Uninstall closes the app and removes startup entries | 3.2.0 era, 4d4e61649 | Windows uninstaller |
| Browse Weather Alerts takes E, not B | 3.2.0, 7b8f43715 | Windows menu letter; BT's B has no conflict |
| Alert browser key and Quick Key Card | 3.2.0, 827aaa071 and 24bd18812 | Windows keyboard shortcuts and key cards |
| QuillVille messages and Family News | 3.2.0, 3fe7c6248 | QuillVille only |
| F1 starts with the focused control; Alert Choices tab help; Release Channel F1 | 3.2.0 and 3.2.2, fc0a788bc and d0fbda34d | Windows F1 help; BT uses H-Chord app help, updated for 1.0.1 |
| Weather tutorials list every source | 3.2.2, a0bd8a89b | Windows tutorials |
| Moving to a new computer guide section | 3.2.4, e901a76bb | About Windows family backup |
| Run every app from source through the shared launcher | 3.2.0 era, 35ea21498 | Windows development launcher |
| No developer material in user guides (gate) | 3.2.0 era, 5660b431c | Windows documentation gate; the BT user guide has no build instructions |
| Recent Rain task called with the task manager's keyword arguments | 3.2.2, d561d78e2 | A Windows task-manager bug; BT calls Recent Rain directly |
| Safe Mode turns CoCoRaHS off | 3.2.1, e34b085cb | BT has no Safe Mode |

## Not ported, and why

- **Next hour.** BT Speak has no 15-minute forecast view, so the 3.2.3 wording has nothing to
  change. It would be a new feature, not a parity fix.
- **Copy Rain Details.** BT reads Rain Details in its standard text viewer; there is no
  clipboard surface to match.
- **Station temperature and wind units.** In 1.0.1 Latest Station Reading still read
  temperature in Fahrenheit and wind in miles per hour, as it did in 1.0. Fixed in 1.0.2: the
  temperature follows Settings > Temperature unit and the wind and gusts follow Settings >
  Wind unit. The distance and height lines follow the temperature unit, as Windows does.
