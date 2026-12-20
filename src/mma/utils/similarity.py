import re
import unicodedata

from rapidfuzz import fuzz

from mma.utils.metadata_cleaner import clean_title

VERSIONS = re.compile(
    r"\b(?:cover|live|remix|mix|acoustic|instrumental|karaoke|slowed|sped up|"
    r"reverb|lofi|lo fi|reaction|interview|lyrics?|8d|edit|reprise|demo|mashup)\b"
)


def normalize(value):
    text = unicodedata.normalize("NFC", clean_title(value))
    # Keep combining marks used in non-Latin scripts.
    return " ".join("".join(
        c if c.isalnum() or unicodedata.category(c).startswith("M") else " "
        for c in text
    ).split())


def credits(value):
    names = (normalize(name) for name in re.split(r"[,;&]", value or ""))
    return {"kk" if name == "k k" else name for name in names if name}


def score(song, candidate):
    title = normalize(song.get("title"))
    artist = normalize(song.get("artist"))
    other = normalize(candidate.get("title"))
    performer = normalize(candidate.get("artist")).removesuffix(" topic")
    if artist and performer == artist:
        other = other.removeprefix(artist + " ") or other

    # A catalog remaster is a reasonable fallback, but prefer the exact release.
    remaster = r"\s+remaster(?:ed)?(?:\s+(?:19|20)\d{2})?$"
    remastered = bool(re.search(remaster, other) and not re.search(remaster, title))
    if remastered:
        other = re.sub(remaster, "", other)

    # YouTube often appends the film name to soundtrack recordings.
    film = re.fullmatch(r'(.+?) from (.+)', other)
    if film and film[1] == title:
        local_album = normalize(song.get("album"))
        if not local_album or re.sub(r" (?:19|20)\d{2}$", "", local_album) == film[2]:
            other = title

    title_ratio = fuzz.ratio(title, other) if title else 0
    artist_ratio = fuzz.ratio(artist, performer) if artist else 0
    local = credits(song.get("artist"))
    remote = credits(candidate.get("artist"))
    duration = song.get("duration") or song.get("duration_seconds")
    length = candidate.get("duration_seconds")
    delta = abs(duration - length) if duration and length else None
    if local and local == remote:
        artist_ratio = 100
    elif local and local < remote and delta is not None and delta <= 3 and title == other:
        # All local credits are present, often alongside soundtrack composers.
        artist_ratio = 97
    points = title_ratio * 0.62 + artist_ratio * 0.30
    if candidate.get("type") == "song":
        points += 4
    if remastered:
        points -= 3
    album = normalize(song.get("album"))
    if album and album == normalize(candidate.get("album")):
        points += 2

    if delta is not None:
        points += 4 if delta <= 5 else 0 if delta <= 10 else -20

    if set(VERSIONS.findall(title)) != set(VERSIONS.findall(other)):
        points -= 40
    if title_ratio < 94 or artist_ratio < 94 or (duration and length and delta > 10):
        points = min(points, 79)
    return dict(candidate, confidence=round(max(0, min(points, 100)), 2))


def sort_candidates(song, candidates):
    unique = {}
    for candidate in candidates:
        key = candidate.get("video_id")
        if key and candidate.get("title"):
            ranked = score(song, candidate)
            if key not in unique or ranked["confidence"] > unique[key]["confidence"]:
                unique[key] = ranked
    return sorted(unique.values(), key=lambda c: (c.get("type") != "song", -c["confidence"]))
