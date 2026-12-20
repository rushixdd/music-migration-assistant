import tempfile
import unittest
from contextlib import chdir, closing
from pathlib import Path
from unittest.mock import patch

from mutagen.id3 import ID3, TIT2, TPE1, TRCK
from typer.testing import CliRunner

from mma.cli import app
from mma.config import AppConfig, save_config
from mma.database.db import get_connection
from mma.repositories.match_repository import MatchRepository


class Workflow(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(chdir(folder))
        self.config = AppConfig(library_path="library")
        save_config(self.config)
        self.file = Path("library/nested/01 Example - Alive.MP3")
        self.file.parent.mkdir(parents=True)
        # MPEG-1 Layer III frames, 128 kbps, 44.1 kHz, empty payload.
        self.file.write_bytes((b"\xff\xfb\x90\x00" + bytes(413)) * 100)
        self.api = self.enterContext(patch("mma.providers.youtube_music_provider.YTMusic")).return_value
        self.api.search.return_value = [
            dict(videoId="one", title="Alive", artists=[{"name": "Example"}], duration_seconds=3)
        ]
        self.runner = CliRunner()

    def command(self, *args, code=0):
        result = self.runner.invoke(app, list(args))
        self.assertEqual(result.exit_code, code, (result.output, result.exception))
        return result.output

    def test_workflow(self):
        original = self.file.read_bytes()
        copy = Path("library/copy.mp3")
        copy.write_bytes(original)
        tags = ID3()
        tags.add(TIT2(encoding=3, text="Alive"))
        tags.add(TPE1(encoding=3, text="Example"))
        tags.add(TRCK(encoding=3, text="2/10"))
        tags.save(copy)
        Path("library/broken.mp3").write_bytes(b"bad")
        self.assertIn("failed 1", self.command("scan"))
        self.assertIn("unchanged 2", self.command("scan"))
        self.assertEqual(original, self.file.read_bytes())
        with closing(get_connection(self.config.database_path)) as db:
            self.assertEqual(db.execute("SELECT MAX(track_number) FROM songs").fetchone()[0], 2)
        self.command("match")
        self.assertEqual(self.api.search.call_count, 1)
        self.command("select")
        self.assertIn("1 unique", self.command("playlist", "Test"))
        self.api.create_playlist.assert_not_called()
        self.command("playlist", "Test", "--apply", code=1)
        self.api.create_playlist.assert_not_called()
        with patch("mma.services.auth_service.setup", return_value="mock"):
            self.command("authenticate")
        self.api.create_playlist.return_value = "PL123"
        self.api.add_playlist_items.return_value = {"status": "STATUS_SUCCEEDED"}
        self.api.get_playlist.return_value = {"owned": True, "tracks": [{"videoId": "one"}]}
        for _ in range(2):
            self.command("playlist", "Test", "--apply")
        self.api.create_playlist.assert_called_once_with("Test", "Music Migration Assistant", privacy_status="PRIVATE")
        self.api.add_playlist_items.assert_called_once_with("PL123", videoIds=["one"], duplicates=True)

    def test_failed_creation_requires_reconciliation(self):
        self.command("scan")
        self.command("match")
        self.command("select")
        with patch("mma.services.auth_service.setup", return_value="mock"):
            self.command("authenticate")
        self.api.create_playlist.side_effect = TimeoutError("private headers")
        self.assertNotIn("private headers", self.command("playlist", "Test", "--apply", code=1))
        self.assertIn("--playlist-id", self.command("playlist", "Test", "--apply", code=1))
        self.api.get_playlist.return_value = {"owned": True, "tracks": [{"videoId": "one"}]}
        self.command("playlist", "Test", "--apply", "--playlist-id", "PL123")
        self.api.create_playlist.assert_called_once()
        self.api.add_playlist_items.assert_not_called()

    def test_failed_auth_preserves_previous_file(self):
        path = Path("config/headers_auth.json")
        path.write_text("previous")
        self.api.get_account_info.side_effect = ValueError("sensitive")
        with patch("mma.services.auth_service.setup", return_value="mock"):
            self.assertNotIn("sensitive", self.command("authenticate", code=1))
        self.assertEqual(path.read_text(), "previous")

    def test_report(self):
        import csv
        self.file.rename(self.file.with_name("=untrusted.mp3"))
        self.command("scan")
        path = Path(self.command("report").strip())
        with path.open(encoding="utf-8-sig", newline="") as source:
            row, = csv.DictReader(source)
        self.assertEqual(row["status"], "No results")
        self.assertEqual(row["filename"], "'=untrusted.mp3")

    def test_migration(self):
        self.command("scan")
        self.command("match")
        with closing(get_connection(self.config.database_path)) as db:
            db.execute("ALTER TABLE songs DROP COLUMN active")
            db.commit()
        self.command("scan")
        self.command("select")
        self.assertIn("0 unique", self.command("playlist", "Test"))
        self.command("match", "--refresh")
        self.command("select")
        self.assertIn("1 unique", self.command("playlist", "Test"))

    def test_review_and_rescan(self):
        self.command("scan")
        self.api.search.return_value.append(dict(self.api.search.return_value[0], videoId="two"))
        self.command("match")
        self.command("select")
        self.assertIn("0 unique", self.command("playlist", "Test"))
        with patch("builtins.input", return_value="2"):
            self.command("review")
        self.command("select")
        self.assertIn("two", self.command("playlist", "Test"))
        self.file.write_bytes(self.file.read_bytes() + bytes(10))
        self.command("scan")
        self.assertIn("0 unique", self.command("playlist", "Test"))
        with closing(get_connection(self.config.database_path)) as db:
            self.assertEqual(MatchRepository(db).get_review_songs()[0]["id"], 1)
