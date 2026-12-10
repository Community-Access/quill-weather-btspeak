# Bundled Alert Cue

`weather_alert.wav` is the existing Quill Weather alert cue from the user's QUILL project:

```text
C:\QUILL\quill\assets\audio\weather_alert.wav
```

The source WAV is copied into this independent BT Speak project so the alert experience keeps the same recognizable sound. No QUILL source code is copied or modified.

Format:

- mono
- 16-bit PCM
- 22,050 Hz
- 0.9 seconds

The BT project can concatenate this exact cue with silence when the user selects more than one repetition. The cue's sound itself is unchanged.

The MIT notice is included in `LICENSE.txt`.
