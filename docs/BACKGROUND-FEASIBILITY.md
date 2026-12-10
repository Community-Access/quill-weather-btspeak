# Background Alert Feasibility on BT Speak 3.1

## Answer

Not as a normal, supportable BT Code Store project today.

A background weather process is technically possible on the device. The BTSpeak Stopwatch
proves the mechanism: a system service starts at boot, remains alive after its UI closes, and
serves requests through a Unix-domain socket. Stephen Clower's December 10, 2026 reply also
confirms that registering a system service is the only present route.

The same reply says Blazie does not want BT Code Store applications to do that. A future
notification API is already being designed for calendar invitations and reminders, and the
Quill Weather request is being considered as that API is tightened for safety. That is the
supportable route to target.

## What Stopwatch teaches

The captured BTSpeak source shows this architecture:

```text
btspeak-stopwatch.service
    -> /BTSpeak/Services/stopwatch-daemon
       -> worker threads
       -> /tmp/stopwatch_timer.sock
       -> BTSpeak.host speech, vibration, and state helpers

Applications/stopwatch
    -> commands sent to the socket
    -> closes without stopping the daemon
```

The service unit is Blazie-installed and uses:

- `Type=simple`;
- `ExecStart=/BTSpeak/Services/stopwatch-daemon`;
- `Restart=always`;
- `User=pi`;
- `WantedBy=multi-user.target`.

The daemon owns its state, worker threads, sound/speech output, and a JSON command socket.
The user-facing Stopwatch application is only a client. The timer therefore continues after
the UI exits.

## Why a BT Code project cannot use this route

BT Code 3.1 runs user projects under Bubblewrap with:

- a read-only system image;
- an isolated `tmpfs` mounted at `/tmp`;
- an isolated runtime directory;
- no user D-Bus session address;
- `no-new-privileges`;
- `--die-with-parent`;
- a Store checker that rejects `.service`, `.socket`, `.timer`, and related systemd units.

Therefore a project-started helper:

- cannot see the Stopwatch service socket merely by naming `/tmp/...`;
- cannot survive closure of the BT Code parent process;
- cannot write a systemd unit into the system;
- cannot become root or use a setuid installer;
- cannot use the user service manager as an ordinary supported project API;
- is rejected at the Store boundary if it ships a unit.

The current system-managed Alarm Clock and Time Announcements services have the same
outside-the-sandbox lifetime, but do not create a permission path for third-party projects.

## What can be built now

Quill Weather 0.1 already supports:

- foreground alert checks when the app is open;
- the exact Quill cue;
- speech and Braille requests;
- severity and muted-event filtering;
- persisted alert-ID deduplication;
- explicit foreground-only Provider Status.

A bounded periodic refresh while the app remains open could be added. It would reduce manual
refreshes but would still stop when the project closes and must be disabled when a modal
dialog, help, or another output path is active.

An unsupported manual service could be installed from a trusted package by a developer, but
it would not be a valid 0.1 Store release. It would also carry restart, uninstall, network,
battery, quiet-hours, speech arbitration, and device-safety responsibilities that BT Code
currently prevents Store authors from managing centrally.

## Recommended route

Keep `main` Store-safe. The correct future integration boundary is:

```text
Quill Weather bounded alert callback
    -> Blazie-owned scheduler
    -> Blazie-owned accessible notification coordinator
```

The callback should supply normalized alert data and a stable key. Blazie should continue to
own process lifetime, retries, battery/network policy, quiet hours, deduplication across
foreground and background checks, speech/Braille arbitration, and cleanup.

The packaged platform request is in `PLATFORM-BACKGROUND-REQUEST.md`. It has been sent, and
the reply indicates the request is reasonable and relevant to the calendar/notification API
work now in progress.

## Release decision

Do not copy Stopwatch's systemd unit into this project.

- Main release: foreground-only, Store-safe 0.1.
- Future supported release: adopt the published scheduler/notification API.
- Any private service prototype: separate experiment, separate installer, explicit consent,
  no Store claim, and no replacement of Blazie's output/safety policy.
