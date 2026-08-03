from dataclasses import dataclass


@dataclass(slots=True)
class YoutubeMatch:

    song_id: int

    video_id: str

    title: str

    artist: str | None

    album: str |None

    duration_seconds: int | None

    confidence: float

    selected: bool = False