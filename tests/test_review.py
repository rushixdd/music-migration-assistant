from mma.config import load_config
from mma.database.db import get_connection
from mma.repositories.match_repository import MatchRepository
from rich import print

config = load_config()

conn = get_connection(
    config.database_path
)

repo = MatchRepository(conn)

songs = repo.get_review_songs()

print(len(songs))
print(songs[0])
for song in songs[:10]:

    print(
        song["artist"],
        "-",
        song["title"],
    )