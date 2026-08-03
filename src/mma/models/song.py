from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(slots=True)
class Song:
    id: int | None = None

    path: Path | None = None
    filename: str | None = None
    extension: str | None = None
    directory: str | None = None

    size: int | None = None
    last_modified: datetime | None = None

    artist: str | None = None
    title: str | None = None
    album: str | None = None
    album_artist: str | None = None
    genre: str | None = None
    year: int | None = None

    track_number: int | None = None
    disc_number: int | None = None
    comment: str | None = None

    duration: float | None = None
    bitrate: int | None = None
    sample_rate: int | None = None
    channels: int | None = None

    has_embedded_art: bool = False