# Quill Weather for BT Speak Documentation

Quill Weather for BT Speak 0.2 is a native **BT UI** application inspired by Quill Weather's portable domain and provider architecture. It is not a renamed Quill Windows build and it does not claim feature parity with Quill Weather 3.x.

Version 0.1 was accepted and published in the BT Code Store. Version 0.2 adds location
browsing, stable default-location behavior, version-aware release notes, location navigation
chords, and detailed H-Chord help throughout the app. It is deployed to the configured
development BT Speak and passed its remote compile check; it has not been submitted to the
Code Store. The app bundles the existing Quill
Weather alert cue as a WAV and implements
forecast, U.S./Canadian alerts, history, around-me, pollen, marine, and storm-awareness
surfaces through native BTSpeak controls. No `C:\QUILL` code is changed or imported at
runtime.

## Documentation set

- [User guide](./USER-GUIDE.md)
- [Release notes](./RELEASE-NOTES.md)
- [Accessibility and keyboard guide](./ACCESSIBILITY.md)
- [Feature parity and gaps](./FEATURE-PARITY.md)
- [Test and verification plan](./TEST-PLAN.md)
- [Privacy, data, and safety](./PRIVACY-AND-SAFETY.md)
- [Technical architecture](./ARCHITECTURE.md)
- [Developer and deployment guide](../README.md)
- [Code Store submission guide](./CODE-STORE-SUBMISSION.md)
- [Managed background-work request](./PLATFORM-BACKGROUND-REQUEST.md)
- [Background alert feasibility](./BACKGROUND-FEASIBILITY.md)

## Quick product statement

Use Quill Weather for BT Speak to find and browse saved locations, read current and historical
weather, review covered U.S./Canadian alerts, compare nearby and storm conditions, and use
speech and Braille through the normal BTSpeak UI. New alerts encountered while the app is
open can play the Quill cue and interrupt with a concise spoken alert. Test Alert exercises
the complete in-app alert path without making a network request. Each app version's "What's
New" notice appears once, and the main menu provides historical release notes.

The BT Code project does not monitor alerts while closed, start at boot, or guarantee
emergency notification delivery. The package includes a concrete request for a Blazie-owned
scheduler and notification API; it does not install or pretend to own a background service.
