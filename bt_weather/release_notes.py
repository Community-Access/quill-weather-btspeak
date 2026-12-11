from __future__ import annotations

RELEASE_NOTES: dict[str, tuple[str, ...]] = {
    "0.2": (
        "All Locations now opens a menu for reading all summaries or jumping directly to a saved city.",
        "Adding another city no longer changes the default location; the first saved city remains the default until you choose another.",
        "What's New appears once after each app-version change. Release Notes keeps earlier versions available.",
    ),
    "0.1": (
        "Initial native BT Speak weather app with saved locations, current conditions, and forecasts.",
        "Includes U.S. and Canadian alerts, history, Weather Around Me, pollen, marine, and storm outlooks.",
        "Provides native speech and Braille UI, source and freshness reporting, alert sound, and local help.",
        "Runs as a foreground BT Code project; it does not check alerts while closed or start at boot.",
    ),
}


def release_versions() -> tuple[str, ...]:
    return tuple(RELEASE_NOTES)


def release_note_lines(version: str) -> list[str]:
    try:
        notes = RELEASE_NOTES[version]
    except KeyError as error:
        raise ValueError(f"Release notes are missing for version {version}.") from error
    return [f"Quill Weather {version}", "", *(f"- {note}" for note in notes)]
