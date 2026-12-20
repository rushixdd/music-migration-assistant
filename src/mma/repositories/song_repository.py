from dataclasses import asdict

from mma.models.song import Song


class SongRepository:
    def __init__(self, connection):
        self.connection = connection

    def get_existing(self, path):
        return self.connection.execute("SELECT * FROM songs WHERE path=?", (str(path),)).fetchone()

    def save(self, song: Song):
        fields = asdict(song)
        fields.pop("id")
        fields["path"] = str(song.path)
        fields["last_modified"] = song.last_modified.isoformat()
        fields["active"] = 1
        # Column names come exclusively from the Song dataclass.
        updates = ", ".join(f"{key}=excluded.{key}" for key in fields)
        self.connection.execute(
            f"INSERT INTO songs ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)}) "
            f"ON CONFLICT(path) DO UPDATE SET {updates}", tuple(fields.values())
        )
