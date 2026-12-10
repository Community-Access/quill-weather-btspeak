from __future__ import annotations

import os
import wave
from pathlib import Path


SOURCE_SOUND = (
    Path(__file__).resolve().parent.parent
    / "sounds"
    / "weather_alert.wav"
)
REPEAT_GAP_SECONDS = 0.15


def sound_path(data_dir: Path, repeat: int) -> Path:
    return data_dir / f"weather-alert-{max(1, min(10, int(repeat)))}.wav"


def ensure_sound(data_dir: Path, repeat: int = 1) -> tuple[Path, float]:
    """Return the existing Quill cue, or a repeated copy of it."""
    count = max(1, min(10, int(repeat)))
    with wave.open(str(SOURCE_SOUND), "rb") as source:
        channels = source.getnchannels()
        sample_width = source.getsampwidth()
        sample_rate = source.getframerate()
        frames = source.readframes(source.getnframes())
        compression = source.getcomptype()
        frame_count = source.getnframes()
    if compression != "NONE":
        raise wave.Error("the alert cue must be an uncompressed WAV")
    duration = frame_count / sample_rate
    if count == 1:
        return SOURCE_SOUND, duration

    path = sound_path(data_dir, count)
    expected_duration = duration * count + REPEAT_GAP_SECONDS * (count - 1)
    if path.exists() and path.stat().st_size > 44:
        return path, expected_duration

    data_dir.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    gap = bytes(int(sample_rate * REPEAT_GAP_SECONDS) * channels * sample_width)
    try:
        with wave.open(str(temporary), "wb") as output:
            output.setnchannels(channels)
            output.setsampwidth(sample_width)
            output.setframerate(sample_rate)
            for index in range(count):
                output.writeframesraw(frames)
                if index + 1 < count:
                    output.writeframesraw(gap)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return path, expected_duration


def play(data_dir: Path, repeat: int = 1) -> float:
    """Play the Quill alert cue through BTSpeak's native WAV player."""
    from BTSpeak import host

    path, duration = ensure_sound(data_dir, repeat)
    host.play_wav(path)
    return duration
