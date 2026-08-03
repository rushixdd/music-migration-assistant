import re

from rapidfuzz import fuzz

from mma.utils.metadata_cleaner import (
    clean_album,
    clean_artist,
    clean_title,
)

NEGATIVE_WORDS = {
    "cover": 30,
    "karaoke": 40,
    "instrumental": 35,
    "lofi": 20,
    "slowed": 20,
    "reverb": 20,
    "remix": 25,
    "dj": 20,
    "8d": 25,
    "live": 25,
    "lyrics": 20,
    "lyric": 20,
    "podcast": 100,
    "novel": 100,
    "reaction": 100,
    "interview": 100,
    "explained": 100,
}


POSITIVE_WORDS = {
    "official": 10,
    "audio": 10,
    "from": 5,
    "song": 5,
}


TYPE_BONUS = {
    "song": 15,
    "album": 8,
    "single": 8,
    "video": 3,
    "artist": -100,
    "playlist": -100,
    "episode": -100,
}


def normalize(text):

    if not text:
        return ""

    text = text.lower()

    text = re.sub(r"\([^)]*\)", " ", text)

    text = re.sub(r"[^a-z0-9 ]", " ", text)

    text = " ".join(text.split())

    return text


def score(song, candidate):

    title = normalize(clean_title(song.get("title")))
    artist = normalize(clean_artist(song.get("artist")))
    album = normalize(clean_album(song.get("album")))

    ctitle = normalize(clean_title(candidate.get("title")))
    cartist = normalize(clean_artist(candidate.get("artist")))
    calbum = normalize(clean_album(candidate.get("album")))

    title_similarity = max(
        fuzz.token_set_ratio(title, ctitle),
        fuzz.token_sort_ratio(title, ctitle),
    )

    partial_similarity = fuzz.partial_ratio(
        title,
        ctitle,
    )

    artist_similarity = fuzz.token_set_ratio(
        artist,
        cartist,
    )

    score = 0

    # -------------------------
    # Base score
    # -------------------------

    score += title_similarity * 0.55
    score += partial_similarity * 0.15
    score += artist_similarity * 0.30

    # -------------------------
    # Positive words
    # -------------------------

    for word, value in POSITIVE_WORDS.items():

        if word in ctitle:

            score += value

    # -------------------------
    # Negative words
    # -------------------------

    for word, value in NEGATIVE_WORDS.items():

        if word in ctitle:

            score -= value

        if word in cartist:

            score -= value

    # -------------------------
    # Exact title
    # -------------------------

    if title == ctitle:

        score += 10

    # -------------------------
    # Artist match
    # -------------------------

    if artist and artist == cartist:

        score += 15

    elif artist and artist_similarity < 40:

        score -= 30

    # -------------------------
    # Album
    # -------------------------

    if album and album == calbum:

        score += 10

    # -------------------------
    # Result type
    # -------------------------

    result_type = (
        candidate.get("type", "")
        .lower()
    )

    score += TYPE_BONUS.get(
        result_type,
        0,
    )

    # -------------------------
    # Duration
    # -------------------------

    local_duration = song.get(
        "duration_seconds"
    )

    yt_duration = candidate.get(
        "duration_seconds"
    )

    if (
        local_duration
        and yt_duration
    ):

        difference = abs(
            local_duration - yt_duration
        )

        if difference <= 2:

            score += 25

        elif difference <= 5:

            score += 20

        elif difference <= 10:

            score += 15

        elif difference <= 20:

            score += 10

        elif difference >= 60:

            score -= 30

    # -------------------------
    # Confidence cap
    # -------------------------

    if artist and artist_similarity < 60:

        score = min(
            score,
            89,
        )

    candidate["confidence"] = round(
        max(
            0,
            min(
                score,
                100,
            ),
        ),
        2,
    )

    return candidate


def sort_candidates(song, candidates):

    scored = []

    seen = set()

    for candidate in candidates:

        video_id = candidate.get(
            "video_id"
        )

        if not video_id:

            continue

        if video_id in seen:

            continue

        seen.add(
            video_id
        )

        scored.append(
            score(
                song,
                candidate,
            )
        )

    scored.sort(
        key=lambda x: x["confidence"],
        reverse=True,
    )

    return scored