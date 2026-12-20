"""Local suggestions. Never write to a YouTube playlist from this module."""
from collections import defaultdict
from datetime import date
from pathlib import Path
import re

from mma.services.catalog import read_cache
from mma.services.migration import destinations
from mma.utils.metadata_cleaner import clean_title

BOLLYWOOD = "Original bollywood songs"
DESI_POP = "Desi Pop \u2022 Non-Film Songs"
NON_FILM_EXAMPLES = {"R7JjuceJzFY", "xoWjZvAkD1M", "C_sz8xoZgbo"}
SOURCE_ONLY = {BOLLYWOOD, "rare gems", "Truck driver core", "Mix Playlists"}
REGIONS = {
    "marathi": "Original Marathi songs", "punjabi": "punjabi", "haryanvi": "Hariyanvi",
    "gujarati": "Gujrati", "bhojpuri": "Bhojpuri", "nepali": "Nepali",
    "tamil": "South Songs", "telugu": "South Songs", "malayalam": "South Songs",
    "kannada": "South Songs", "korean": "Korean", "japanese": "Japanese",
    "urdu": "Pakistani/Urdu Songs", "pakistani": "Pakistani/Urdu Songs",
}
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


def decade(year):
    start = year // 10 * 10
    return f"{start}s Bollywood Songs ({start}\u2013{start+9})"


def album_key(text):
    text = YEAR.sub("", clean_title(text)).replace("original motion picture soundtrack", "")
    return re.sub(r"[\W_]", "", text)


def examples(folder):
    samples = read_cache(folder / "playlist-examples.json")
    names = set()
    for row in read_cache(folder / "playlist-index.json"):
        name = row["name"]
        names.add(name)
        if re.fullmatch(r"PL[\w-]+", row["id"]):
            extra = read_cache(folder / f"examples-{row['id']}.json")
            if extra:
                samples.setdefault(name, []).extend(extra)
    memberships = defaultdict(set)
    for name, tracks in samples.items():
        for track in tracks:
            memberships[track["video"]].add(name)
    return memberships, names, len(samples)


def suggest(rows, sources, catalog_year, known_albums):
    row = rows[0]
    album = album_key(row["album"])
    local = {album_key(r["local_album"]) for r in rows}
    years = {r["year"] for r in rows if r["year"]}
    for r in rows:
        years.update(map(int, YEAR.findall(r["local_album"] or "")))
    years = {y for y in years if 1900 <= y <= date.today().year}
    genre = " ".join(r["genre"] or "" for r in rows).casefold()
    text = " ".join(" ".join(r[k] or "" for k in ("title","local_title","filename","local_album","album"))
                    for r in rows).casefold().replace("_", " ")
    explicit = BOLLYWOOD in sources or bool(re.search(r"\b(?:bollywood|bollwood)\b", genre))
    regional = {name for word,name in REGIONS.items()
                if re.search(rf"\b{word}\b", genre+" "+text) or word+"mp3" in genre}
    soundtrack = "original motion picture soundtrack" in (row["album"] or "").casefold()
    film = explicit or album in known_albums or soundtrack
    version = None
    if re.search(r"\bmash[ -]?up", text):
        version = "Mashups hope you like"
    elif re.search(r"\b(remix|mix|dj|rework|bootleg|club mix)\b", text):
        version = "Marathi Dj" if "Original Marathi songs" in regional else "Bollywood Remix" if film else ""
    elif re.search(r"\b(cover|rendition|unplugged|acoustic|reprise|recreated)\b", text):
        version = "Rendition"
    elif re.search(r"\b(instrumental|bgm|theme)\b", text):
        version = "Instrumental theme"
    elif re.search(r"\b(live|edit|slowed|sped up|lofi|lo-fi|ringtone|karaoke)\b", text):
        version = ""
    direct = sorted(sources - SOURCE_ONLY - {decade(1940)})
    if row["video_id"] in NON_FILM_EXAMPLES:
        return [DESI_POP], "High", "Exact recording supplied as a non-film example"
    if direct:
        return direct, "High", "Same YouTube ID in existing playlist sample"
    if version is not None:
        return ([version] if version else []), "Review", "Version marker in title, file or album"
    if regional:
        return sorted(regional), "Review", "Regional tag or filename clue"
    if film:
        combined = years | ({catalog_year} if catalog_year else set())
        if combined and min(combined)<1950:
            return [], "Review", "Before 1950. Choose a destination manually"
        if len(combined)>1 and len({year//10 for year in combined})==1:
            return [decade(min(combined))], "Review", "Years differ within this decade. Check original release"
        if len(years)>1 or (years and catalog_year and catalog_year not in years):
            return [], "Review", "Conflicting years. Check original release"
        year = next(iter(years), catalog_year)
        if not year:
            return [], "Review", "Missing original release year"
        evidence = ("Bollywood tag or playlist" if explicit else
                    "Album shared with a Bollywood track" if album in known_albums else
                    "Soundtrack only. Check language")
        title_years = {int(y) for y in YEAR.findall(row["title"] or "")}
        strong = (explicit and catalog_year in years and album and local == {album}
                  and not (title_years - years) and year >= 1950
                  and not re.search(r"\b(?:hits|best of|collection|tribute|jukebox|compilation)\b",text)
                  and all(r["type"]=="song" for r in rows))
        return [decade(year)], "High" if strong else "Review", evidence + (
            " / album and years agree" if strong else " / confirm film and year")
    for pattern, name in [(r"\bghazal|\bsufi", "Sufi Gazal"), (r"\bhip[ -]?hop\b", "Hip hop"),
                          (r"\bedm\b", "Edm"), (r"\bindie\b", "Indie")]:
        if re.search(pattern, genre):
            return [name], "Review", "Genre tag"
    return [], "Review", "Insufficient evidence"


def preview(db):
    folder = Path(db.execute("PRAGMA database_list").fetchone()[2]).parent
    years = read_cache(folder / "catalog-years.json")
    memberships, names, sample_count = examples(folder)
    plans = destinations(db)
    groups = defaultdict(list)
    albums = set()
    for row in db.execute("""
        SELECT m.video_id,m.artist,m.title,m.album,m.type,s.filename,s.id,s.year,s.genre,
               s.album AS local_album,s.title AS local_title
        FROM songs s JOIN youtube_matches m ON s.id=m.song_id
        WHERE active AND selected AND review_state='' ORDER BY m.title COLLATE NOCASE,s.id
    """):
        video = row["video_id"]
        groups[video].append(row)
        if BOLLYWOOD in memberships[video] or re.search(r"\b(?:bollywood|bollwood)\b",row["genre"] or "",re.I):
            albums.add(album_key(row["album"]))
    albums.discard("")
    items = []
    for video, rows in groups.items():
        if video in plans:
            continue
        first = rows[0]
        catalog = years.get(video)
        picks, level, reason = suggest(rows, memberships[video], catalog, albums)
        names.update(picks)
        items.append(dict(video=video, title=first["title"], artist=first["artist"],
                          album=first["album"], files=[r["filename"] for r in rows],
                          years=sorted({r["year"] for r in rows if r["year"]}), catalog=catalog,
                          sources=sorted(memberships[video]), picks=picks, level=level, reason=reason))
    names.update(d["name"] for values in plans.values() for d in values)
    names.add(DESI_POP)
    names.update(decade(y) for y in range(1950, 2030, 10))
    return dict(items=items, names=sorted(names-SOURCE_ONLY-{decade(1940)}), samples=sample_count)


def approve(db, choices):
    if not isinstance(choices, dict) or not choices or len(choices)>5000:
        raise ValueError
    with db:
        db.execute("BEGIN IMMEDIATE")
        available = {r["video"]:r for r in preview(db)["items"]}
        for video, pick in choices.items():
            current = available.get(video)
            if not current or current["picks"] != pick["original"] or current["level"] != pick["level"]:
                raise ValueError
            names = pick["names"]
            if not isinstance(names,list) or not names or len(names)>50:
                raise ValueError
            for name in set(names):
                if not isinstance(name,str) or not 1<=len(name.strip())<=100 or any(c in name for c in "<>\n\r"):
                    raise ValueError
                db.execute("INSERT INTO destinations VALUES (?,?)", (video,name.strip()))
