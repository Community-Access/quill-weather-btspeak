# Quill Weather for BT Speak Documentation

Quill Weather for BT Speak 1.0.1 is a native **BT UI** application inspired by Quill Weather's portable domain and provider architecture. It is not a renamed Quill Windows build and does not reproduce Quill's Windows-only services.

Version 1.0 adds regional alert browsing for NWS, ECCC, MET Norway, and MeteoAlarm; separate
alert-browser filters and detail views; compact reports across supported weather surfaces;
direct coordinate search; and saved-location reordering. Version 1.0.1 adds Recent Rain
(NOAA estimates and nearby CoCoRaHS volunteer gauges) and a better-suited, clearly named
station for Latest Station Reading. Device testing and Code Store
verification are not complete or claimed here. The app bundles an existing alert cue as a
WAV and implements forecast, history, nearby conditions, pollen, marine, and storm-awareness
surfaces through native BTSpeak controls. No `C:\QUILL` code is changed or imported at
runtime.

## Documentation set

- [User guide](./USER-GUIDE.md)
- [Release notes](./RELEASE-NOTES.md)
- [Accessibility and keyboard guide](./ACCESSIBILITY.md)
- [Feature parity and gaps](./FEATURE-PARITY.md)
- [1.0.1 change review against Quill Weather 3.2.1 to 3.2.4](./PARITY-1.0.1.md)
- [Test and verification plan](./TEST-PLAN.md)
- [Privacy, data, and safety](./PRIVACY-AND-SAFETY.md)
- [Technical architecture](./ARCHITECTURE.md)
- [Developer and deployment guide](../README.md)
- [Code Store submission guide](./CODE-STORE-SUBMISSION.md)
- [Managed background-work request](./PLATFORM-BACKGROUND-REQUEST.md)
- [Background alert feasibility](./BACKGROUND-FEASIBILITY.md)

## Quick product statement

Use Quill Weather for BT Speak to find, browse, and reorder saved locations, read current and
historical weather, review covered U.S., Canadian, Norwegian, and MeteoAlarm alerts, compare
nearby and storm conditions, and use
speech and Braille through the normal BTSpeak UI. New alerts encountered while the app is
open can play the Quill cue and interrupt with a concise spoken alert. Test Alert exercises
the complete in-app alert path without making a network request. Each app version's "What's
New" notice appears once, and the main menu provides historical release notes.

The BT Code project does not monitor alerts while closed, start at boot, or guarantee
emergency notification delivery. The package includes a concrete request for a Blazie-owned
scheduler and notification API; it does not install or pretend to own a background service.
