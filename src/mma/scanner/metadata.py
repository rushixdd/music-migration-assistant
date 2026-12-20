import re
from datetime import datetime
from pathlib import Path

from mutagen import File, MutagenError
from mma.scanner.filename_parser import parse_filename

from mma.models.song import Song


def _first(tag):

    if not tag:
        return None

    if isinstance(tag, list):
        tag = tag[0]

    text = str(tag).strip()
    return None if text.casefold() in {"", "unknown", "unknown artist", "unknown title", "untitled", "track"} else text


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
        raise MutagenError("Unrecognized audio")

    song.duration = getattr(audio.info, "length", None)
    song.bitrate = getattr(audio.info, "bitrate", None)
    song.sample_rate = getattr(audio.info, "sample_rate", None)
    song.channels = getattr(audio.info, "channels", None)

    song.artist = _first(audio.get("artist"))
    song.title = _first(audio.get("title"))
    song.album = _first(audio.get("album"))
    song.album_artist = _first(audio.get("albumartist"))
    song.genre = _first(audio.get("genre"))

    artist, title = parse_filename(path.stem)
    if not song.title or re.fullmatch(r"track\s*\d+", song.title, re.I):
        song.title = title
    if not song.artist and artist:
        # A title-first filename with a reliable title tag is unambiguous.
        song.artist = title if song.title.casefold() == artist.casefold() else artist
        if song.artist.casefold() == song.title.casefold():
            song.artist = None
    for key, field in (("tracknumber", "track_number"), ("discnumber", "disc_number")):
        value = (_first(audio.get(key)) or "").split("/")[0]
        if value.isdecimal() and len(value) <= 6:
            setattr(song, field, int(value))

    year = _first(audio.get("date"))

    if year:

        try:
            song.year = int(year[:4])

        except ValueError:
            pass

    return song