# Quill Weather for BT Speak Help

Quill Weather for BT Speak is a native BT UI weather application inspired by Quill Weather's portable provider and data-model architecture.

Current Weather presents active alert status first, then current conditions, forecast, and source/freshness information.

Active Alerts opens a list of alerts. Press Enter to read the full alert. A result that says alerts could not be checked is not the same as no alerts.

Locations lets you search, save, select, and delete places. The first saved location becomes
the default; adding later places does not change it. Select a saved place to change the
default. All Locations opens direct reports for each saved place or the combined summary.

After an app update, "What's New" is shown once for that version. Choose Release Notes from
the main menu to review current or historical changes.

Settings controls temperature and wind units, forecast length, report details, alert sound,
minimum severity, muted alert names, and history years.

Weather History provides past-date, same-date-over-years, and date-range reports. More
Weather provides nearby precipitation, nearby NWS stations, forecaster text, hazardous and
severe outlooks, tropical storms, pollen, marine conditions, and a comparison with usual
weather.

Provider Status explains which source supplied the report, whether the result is current
or stale, when it was checked, and any provider limitation. It also explicitly reports that
background checks are not available in the current BT Code sandbox.

Test Alert plays the Quill Weather alert cue, interrupts with a test message, sends the message to Braille when a display is attached, and opens the full test details. It does not contact a provider or change real alert history.

In Settings, Play a sound for new alerts controls the cue. Alert sound repetitions chooses one through five copies of the same cue with a short silence between them. Disabling sound does not disable alert text or speech.

Press Z-Chord or Escape to leave the current menu. H-Chord opens the topic for the current application context.

This BT Code version is supplemental weather information. It is not guaranteed emergency
alert delivery, and the normal project sandbox cannot start a background service when the
device boots. A platform request for a managed scheduler and accessible deduplicated
notification service is included in the packaged documentation.
