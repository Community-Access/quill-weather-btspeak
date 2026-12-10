# Platform Background Work Request

## Why this is included with Quill Weather

Quill Weather's native BT Code user interface can already identify, deduplicate, sound,
and read new alerts while the project is open. The current BT Code sandbox cannot keep an
ordinary Code Store project running after the user closes it and cannot post a project-owned
system notification.

This document is included with the 0.1 package so the intended platform integration is part
of the product, not a hidden assumption. It is also based on the observed BTSpeak precedent:
Alarm Clock runs in `btspeak-alarm-clock.service`, and Time Announcements runs in
`btspeak-time-announcements.service`. Those are Blazie-installed managed services, not
examples of systemd units that a BT Code project can submit.

Stephen Clower's December 10, 2026 reply confirmed that a developer technically can
register a system service, using the Stopwatch daemon as the example, but that Blazie does
not want BT Code Store applications to take that route. The reply also stated that a
notification API is in development for calendar, invitations, and reminders, and that this
request is reasonable and will be considered. The detailed feasibility analysis is in
`BACKGROUND-FEASIBILITY.md`.

## Requested capability

Blazie should own a small sandbox-safe background scheduler and a deduplicated accessible
notification service. Third-party projects should not receive root, raw systemd registration,
unsandboxed keyboard ownership, or broad system-file access.

The proposed scheduler contract is:

```python
background.register(
    "weather-alerts",
    interval_minutes=10,
    network=True,
    run=check_alerts,
)
```

The platform would own:

- process lifetime and startup;
- the BT Code sandbox;
- network and battery policy;
- backoff and retry;
- quiet hours;
- maximum job count and duration;
- pause, resume, and cancellation;
- cleanup when the project is removed or disabled;
- last run, next run, last success, and last error status.

Quill Weather would provide only a bounded alert-check callback. It would not install a
system service, create a service file, or start an independent daemon.

## Requested notification contract

The platform-owned notification method should accept:

- a stable deduplication key;
- the project identifier;
- a title and authoritative body;
- priority and interruption policy;
- optional sound or vibration;
- Braille presentation;
- quiet-hours behavior;
- expiry, update, and clear;
- delivery history;
- an optional action that opens the project.

For example:

```python
notifications.post(
    app="quill-weather",
    key="source-alert-id",
    title="Severe Thunderstorm Warning",
    body=official_alert_text,
    priority=notifications.URGENT,
    interrupt=True,
    sound="weather-alert",
)
```

The platform should own speech coordination and remember delivered keys. The same identifier
must not be announced twice when a foreground refresh follows a background check.

## Quill Weather adoption plan

If a supported API is published:

1. Register one opt-in alert job for the selected default location.
2. Keep the current persisted deduplication identifiers and muted-event rules.
3. Pass only normalized, already-fetched alert data to the platform notification service.
4. Use a conservative default interval; never use unrestricted polling.
5. Pause on user request, quiet hours, metered or unavailable networking, low power, and
   provider backoff signals.
6. Make last run, next run, and last error readable from Provider Status.
7. Retain the current foreground check when the project is open.
8. Include device tests for deduplication, restart, disable, quiet hours, deletion, and
   no-network behavior.

## 0.1 behavior

Version 0.1 does **not** call an unsupported background module and does not create a
service. Alerts are checked only while the project is open. Provider Status and Help say
this explicitly. A normal refresh, Test Alert, stored alert history, or the bundled WAV does
not imply closed-app monitoring.

## Related request

The broader developer-facing request is maintained as `ask.md` in the Windows development
workspace. That request has already been sent to Blazie. This packaged copy is
intentionally standalone and remains useful as a release companion. Credentials, device
keys, and installation details are not part of either document.
