import os
import sqlite3
import threading
import unittest
from unittest.mock import patch
from mma.providers.youtube_music_provider import video_id_from_link
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from mma.config import AppConfig
from mma.database.db import initialize_database
from mma.web import ReviewHandler, ImportJob


class WebReview(unittest.TestCase):
    def test_links(self):
        for link in ["https://music.youtube.com/watch?v=abcdefghijk&list=123",
                     "https://youtu.be/abcdefghijk?si=abc", "https://www.youtube.com/shorts/abcdefghijk"]:
            self.assertEqual(video_id_from_link(link), "abcdefghijk")
        for link in ["https://youtube.com.example/watch?v=abcdefghijk", "https://youtube.com/playlist?list=abc",
                     "https://youtu.be/short", "https://youtube.com/watch?v=abcdefghijk&v=12345678901"]:
            self.assertIsNone(video_id_from_link(link))

    @unittest.skipUnless(os.getenv("MMA_BROWSER_TEST"), "Optional Chrome integration test")
    def test_review(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        path = str(folder / "test.db")
        initialize_database(path)
        track = folder / "sample.mp3"
        track.write_bytes(b"0123456789")
        with closing(sqlite3.connect(path)) as db:
            db.execute("INSERT INTO songs(path,title,filename) VALUES (?, 'Title', 'sample.mp3')", (str(track),))
            db.execute("INSERT INTO youtube_matches(song_id,video_id,title,confidence) VALUES (1,'abcdefghijk','Candidate',87)")
            db.execute("UPDATE songs SET duration=120")
            db.execute("UPDATE youtube_matches SET type='song',duration_seconds=122")
            db.commit()
        with self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), ReviewHandler)) as server:
            server.config = AppConfig(database_path=path, library_path=str(folder))
            server.job = ImportJob(path)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(channel="chrome", headless=True)
                    page = browser.new_page()
                    page.set_default_timeout(5000)
                    url = f"http://127.0.0.1:{server.server_port}"
                    page.goto(url)
                    page.route("https://www.youtube-nocookie.com/**", lambda route: route.abort())
                    page.get_by_text("Play", exact=True).click()
                    self.assertIn("/embed/abcdefghijk", page.locator("iframe").get_attribute("src"))
                    page.get_by_text("Reject video", exact=True).click()
                    page.locator("#restoreVideos").wait_for()
                    page.reload()
                    page.locator("#restoreVideos").click()
                    page.locator(".match .primary").wait_for()
                    page.keyboard.press("s")
                    page.locator("#empty").wait_for()
                    page.reload()
                    page.get_by_text("Set aside (1)").click()
                    page.locator("#restore").click()
                    page.locator("#empty").wait_for()
                    page.click("#pending")
                    page.locator(".match .primary").wait_for()
                    page.keyboard.press("1")
                    page.locator("#undo").wait_for()
                    page.reload()
                    page.locator("#saved").click()
                    page.locator(".chosen").wait_for()
                    with patch("mma.web.YoutubeMusicProvider.lookup", return_value={
                        "video_id": "12345678901", "title": "Correct song", "artist": "Artist", "type": "video"
                    }):
                        page.fill("#linkInput", "https://youtu.be/12345678901")
                        page.click("#linkForm button")
                        page.locator(".match .kind.video").wait_for()
                        page.get_by_text("Use this link").click()
                        page.locator(".chosen .kind.video").wait_for()
                        page.locator(".chosen").get_by_text("Correct song").wait_for()
                        page.click("#musicOnly")
                        page.get_by_text("2s longer than local audio").wait_for()
                        self.assertEqual(page.locator(".match .kind.video").count(), 0)
                        page.click("#videoOnly")
                        page.locator(".chosen .kind.video").wait_for()
                        self.assertEqual(page.locator(".match .kind.song").count(), 0)
                        page.click("#undo")
                        page.locator(".chosen").get_by_text("Candidate").wait_for()
                    page.locator("#clear").click()
                    page.locator("#undo").click()
                    page.locator(".chosen").wait_for()
                    self.assertEqual(page.request.get(url+"/audio/1", headers={"Range":"bytes=1-3"}).body(), b"123")
                    self.assertEqual(page.request.post(url+"/select",data={"song":1}).status,403)
                    with closing(sqlite3.connect(path)) as db:
                        copy = folder / "second.mp3"
                        copy.write_bytes(track.read_bytes())
                        db.execute("UPDATE songs SET size=10, duration=120")
                        db.execute("INSERT INTO songs(path,title,filename,size,duration) VALUES (?,'Second','second.mp3',10,150)", (str(copy),))
                        db.execute("INSERT INTO youtube_matches(song_id,video_id,title,selected) VALUES (2,'abcdefghijk','Candidate',1)")
                        db.execute("UPDATE songs SET duration=121 WHERE id=2")
                        db.executemany("INSERT INTO fingerprints(song_id,fingerprint) VALUES (?, 'same')", [(1,), (2,)])
                        db.commit()
                    page.reload()
                    page.get_by_text("Audio matches (2)").click()
                    page.get_by_text("Matching audio fingerprint").wait_for()
                    with closing(sqlite3.connect(path)) as db:
                        db.execute("UPDATE songs SET duration=150 WHERE id=2")
                        db.commit()
                    page.reload()
                    page.get_by_text("Exact files (1)").click()
                    page.locator("#group small").wait_for()
                    page.get_by_text("Duplicates (1)").click()
                    page.get_by_text("Duration difference", exact=False).wait_for()
                    self.assertEqual(page.locator("#group button").count(), 2)
                    page.click("#backup")
                    page.get_by_text("Backup verified", exact=False).wait_for()
                    page.fill("#planName","Test destination")
                    page.click("#assign button")
                    page.locator("#tags button").wait_for()
                    self.assertEqual(page.locator("#stage-waiting b").inner_text(),"2")
                    page.click("#edgeOpen")
                    with patch("mma.services.edge_import.run_batch") as run:
                        run.return_value = [dict(local="Mix", name="Mix", id=None,
                                                 videos=["abcdefghijk"], missing=["abcdefghijk"])]
                        page.click("#edgePreview")
                        page.locator("#edgeApply").wait_for()
                        self.assertTrue(page.is_disabled("#edgeApply"))
                        page.check("#edgeCreate")
                        self.assertTrue(page.is_enabled("#edgeApply"))
                        page.click("#edgeClose")
                    page.click("#playlist")
                    self.assertTrue(page.is_checked("#assignedOnly"))
                    self.assertEqual(page.input_value("#name"), "Test destination")
                    page.click("#preview")
                    page.get_by_text("Confirm creation").wait_for()
                    self.assertEqual(page.locator("#previewList li").count(), 1)
                    with patch("mma.services.playlist_service.authenticated") as auth:
                        client = auth.return_value
                        client.create_playlist.return_value = "PLtest"
                        client.add_playlist_items.return_value = {"status": "STATUS_SUCCEEDED"}
                        client.get_playlist.return_value = {"owned": True, "tracks": [{"videoId":"abcdefghijk"}]}
                        page.click("#apply")
                        page.get_by_text("Playlist verified.", exact=False).wait_for()
                        page.click("#preview")
                        page.get_by_text("Confirm update").wait_for()
                        client.create_playlist.assert_called_once()
                        page.click("#close")
                        page.wait_for_function("document.querySelector('#stage-confirmed b').textContent==='2'")
                        page.click("#stage-confirmed")
                        page.click("#clear")
                        page.wait_for_function("document.querySelector('#stage-confirmed b').textContent==='1'")
                    with closing(sqlite3.connect(path)) as db:
                        db.execute("DELETE FROM destinations")
                        db.execute("UPDATE songs SET genre='Bollywood',album='Film',year=2012")
                        db.execute("UPDATE youtube_matches SET type='song',album='Film'")
                        db.commit()
                    (folder/"catalog-years.json").write_text('{"abcdefghijk":2012}')
                    page.goto(url+"/classify")
                    page.locator("#high:enabled").wait_for()
                    page.click("#high")
                    page.get_by_text("1 local plans saved.").wait_for()
                    with closing(sqlite3.connect(path)) as db:
                        self.assertEqual(db.execute("SELECT count(*) FROM destinations").fetchone()[0],1)
                    browser.close()
            finally:
                server.shutdown()
