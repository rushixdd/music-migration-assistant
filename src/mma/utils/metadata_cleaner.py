import re


JUNK_PATTERNS = [
    r"www\.[a-z0-9.-]+",
    r"songs\.?pk",
    r"songspk",
    r"djmaza(\.info|\.com)?",
    r"freshmaza(\.info)?",
    r"downloadming(\.com|\.se)?",
    r"mobilekida(\.com)?",
    r"gomaza(\.in)?",
    r"mymp3singer(\.com)?",
    r"mp3marathi(\.com)?",
    r"pagalworld",
    r"mr[- ]?jatt",
    r"raagtune",
    r"ming",
    r"\.link",
]


def _cleanup(text: str) -> str:

    text = text.lower()

    text = re.sub(r"\.(mp3|m4a|flac|wav)$", "", text)

    text = re.sub(r"^\d+\s*[-._]*\s*", "", text)

    for pattern in JUNK_PATTERNS:
        text = re.sub(pattern, " ", text)

    text = re.sub(r"\[[^\]]*]", " ", text)
    text = re.sub(r"\([^)]*\)", " ", text)

    text = re.sub(r"\b(19|20)\d{2}\b", " ", text)

    text = re.sub(
        r"\b(128|192|256|320)\s?kbps\b",
        " ",
        text,
    )

    text = re.sub(
        r"\b(official|audio|video|full song|full video)\b",
        " ",
        text,
    )

    text = re.sub(r"[-_]+", " ", text)

    text = re.sub(r"\s+", " ", text)

    return text.strip()


def clean_title(title: str | None) -> str:

    if not title:
        return ""

    return _cleanup(title).title()


def clean_artist(artist: str | None) -> str:

    if not artist:
        return ""

    artist = _cleanup(artist)

    artist = artist.replace("&", ",")

    artist = re.sub(
        r"\b(feat|feat\.|ft|ft\.|featuring)\b",
        ",",
        artist,
    )

    artist = artist.replace(".", "")

    artist = re.sub(r"\s*,\s*", ", ", artist)

    artist = re.sub(r"\s+", " ", artist)

    aliases = {
        "k k": "kk",
        "k.k": "kk",
        "kay kay": "kk",
    }

    for old, new in aliases.items():
        artist = artist.replace(old, new)

    return artist.strip().title()


def clean_album(album: str | None) -> str:

    if not album:
        return ""

    return _cleanup(album).title()