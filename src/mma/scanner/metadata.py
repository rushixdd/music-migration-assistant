from datetime import datetime
from pathlib import Path

from mutagen import File

from mma.models.song import Song


def _first(tag):

    if not tag:
        return None

    if isinstance(tag, list):
        return str(tag[0])

    return str(tag)


def read_metadata(path: Path) -> Song:

    audio = File(path, easy=True)

    stat = path.stat()

    song = Song(
        path=path,
        filename=path.name,
        extension=path.suffix.lower(),
        directory=str(path.parent),
        size=stat.st_size,
        last_modified=datetime.fromtimestamp(stat.st_mtime),
    )

    if audio is None:
        return song

    song.duration = getattr(audio.info, "length", None)
    song.bitrate = getattr(audio.info, "bitrate", None)
    song.sample_rate = getattr(audio.info, "sample_rate", None)
    song.channels = getattr(audio.info, "channels", None)

    song.artist = _first(audio.get("artist"))
    song.title = _first(audio.get("title"))
    song.album = _first(audio.get("album"))
    song.album_artist = _first(audio.get("albumartist"))
    song.genre = _first(audio.get("genre"))

    year = _first(audio.get("date"))

    if year:

        try:
            song.year = int(year[:4])

        except ValueError:
            pass

    return song