from contextlib import closing

import typer

from mma.config import load_config
from mma.services.fingerprint_service import identification
from mma.database.db import get_connection
from mma.providers.youtube_music_provider import RateLimit, ServiceError, YoutubeMusicProvider
from mma.repositories.match_repository import MatchRepository
from mma.utils.metadata_cleaner import clean_title
from mma.utils.similarity import sort_candidates


def search_ranked(provider, song, query):
    results = provider.search(query)
    ranked = sort_candidates(song, results)
    music = [item for item in ranked if item.get("type") == "song"]
    if music and music[0]["confidence"] < 80:
        try:
            videos = provider.search(query, videos_only=True)
        except RateLimit:
            raise
        except ServiceError:
            typer.echo("Video fallback unavailable. Keeping music suggestions.", err=True)
        else:
            ranked = sort_candidates(song, [*results, *videos])
    tracks = [item for item in ranked if item.get("type") == "song"]
    others = [item for item in ranked if item.get("type") != "song"]
    return tracks[:10] + others[:3 if tracks else 10]


class MatchService:
    def run(self, refresh=False, expand=False):
        config = load_config()
        matched = failed = empty = 0
        with closing(get_connection(config.database_path)) as db, closing(YoutubeMusicProvider()) as provider:
            repo = MatchRepository(db)
            for song in repo.get_review_songs():
                previous = repo.get_candidates(song["id"])
                if previous and not (refresh or expand):
                    continue
                info = identification(db, song["id"])
                if info:
                    song.update(title=info["title"], artist=info["artist"])
                title = clean_title(song["title"] or song["filename"])
                artist = clean_title(song["artist"])
                query = f"{artist} {title}".strip() or clean_title(song["filename"])
                if not query:
                    empty += 1
                    continue
                try:
                    ranked = search_ranked(provider, song, query)
                    if not ranked and title and title != query:
                        ranked = search_ranked(provider, song, title)
                except RateLimit:
                    raise
                except ServiceError as exc:
                    failed += 1
                    typer.echo(f"Song {song['id']} - {exc}", err=True)
                    continue
                if ranked:
                    if expand:
                        seen = {item["video_id"] for item in ranked}
                        ranked.extend(item for item in previous if item["video_id"] not in seen)
                    if repo.save_candidates(song["id"], ranked):
                        matched += 1
                else:
                    empty += 1
        typer.echo(f"Matched {matched}, no results {empty}, failed {failed}")
        if failed:
            raise typer.Exit(1)
