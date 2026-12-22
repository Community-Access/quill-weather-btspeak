# Accessibility and Keyboard Guide

## Product model

Quill Weather for BT Speak uses option 2: the native BT UI model. It does not draw a custom screen or depend on Desktop Mode.

## Keyboard contract

### Main menu

- Enter or Dot 8: activate
- Dot 1-Chord or Backspace/Up: previous
- Dot 4-Chord or Space/Down: next
- letter shortcut: activate that row
- Z-Chord or Escape: leave
- M-Chord or F10: app menu where provided
- H-Chord: context help

### All Locations

- Dots 3-5-6-Chord: select the next summary or saved location
- Dots 2-3-6-Chord: select the previous summary or saved location
- Enter or Dot 8: open the selected report
- The list wraps at either end; H-Chord opens app-specific help in the menu and report viewers.

### Saved-location order

- In Locations, select a saved location before using a reorder chord.
- Dots 3-5-6-Chord moves that location down; dots 2-3-6-Chord moves it up.
- The app keeps the selected item focused after moving it and does not change the default.
- At either end, the app reports that the location cannot move farther.

### Alert browsing

- Browse Alerts names the data source and geographic coverage before presenting results.
- Severity, hazard, and text filters are separate controls and do not overwrite alert-watch
  settings.
- A provider failure is not presented as an empty alert list. Stale cached feeds are labeled.
- MeteoAlarm results state that coverage is country-wide and preserve issuer attribution and
  its delay disclaimer.

### Main shortcuts

- C: Current Weather
- A: Active Alerts
- H: Hourly Forecast
- O: All Locations
- Y: Weather History
- M: More Weather
- L: Locations
- S: Settings
- T: Test Alert
- P: Provider Status
- R: Release Notes

### Forms

- Tab: next field
- Shift+Tab: previous field
- Enter: confirm or finish where the form permits
- Escape/Z-Chord: cancel the form
- Meta S: finish from a supported form location

### Destructive action

Delete Location defaults to No. Canceling cannot remove the location.

## Speech ownership

Menus and standard dialogs own their normal labels and feedback. The alert path deliberately adds immediate speech:

1. play the selected cue when sound is enabled;
2. wait for the cue's bounded duration on physical hardware;
3. interrupt with one concise alert sentence through `say_brl`;
4. preserve full authoritative details for the viewer.

The simulator records `sound.requested`, `speech.requested`, `braille.requested`, and viewer events. Those events are not proof of tactile or audio fidelity.

## Alert language

The app does not equate source failure with no alerts. It has distinct wording for:

- no active alerts;
- source unsupported for this region;
- source unavailable;
- stale result;
- current result.

Test Alert is clearly identified as a test and does not use a real provider result.

## Braille requirements

- Menus have concise row labels.
- Alert labels include event, area, and severity.
- Long alert descriptions use the read-only viewer rather than a single-line menu.
- Forecast lines are whole, speech-ready phrases.
- No critical meaning depends only on a sound.

## Cognitive accessibility

- The main menu stays stable.
- Current Weather always uses the same order.
- Source/freshness follows forecast information rather than interrupting it.
- Destructive defaults are conservative.
- Errors say what failed and what remains available.
- Unit choices persist.
- Repeated alert refreshes do not repeat the alert cue.
- Muted alert terms suppress both display and the new-alert path.
- Unsupported source coverage is named instead of being presented as all-clear.
- Provider Status explains the closed-project limitation in plain text.

## Manual screen-reader checks

1. Navigate every main row without sighted assistance.
2. Open and cancel Locations.
3. Correct a settings field and move backward/forward.
4. Cancel and verify no save occurred.
5. Open Test Alert and hear exactly one cue sequence plus one immediate alert sentence.
6. Open a full alert and navigate all text.
7. Disable alert sound and verify spoken alert still works.
8. Test with no attached display and, separately, an attached Braille display.
9. Test with speech punctuation settings changed.
10. Verify no visual-only error or status indicator exists.
11. Navigate All Locations with one failed location among successful locations.
12. Open every More Weather viewer and cancel with Z-Chord.
13. Cancel Current Location after the returned city is spoken.
14. Confirm History uses speech-ready dates, units, and source credits.
15. Confirm a muted alert term is not sounded, spoken, or shown through the alert path.
16. On the first launch of a version, navigate and dismiss the "What's New" viewer; restart
    and confirm it is not shown again for that version.
17. Open Release Notes and review both current and historical entries.
18. Browse All Locations, open a saved location, and confirm the default is unchanged.
