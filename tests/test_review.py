import unittest

from mma.scanner.filename_parser import parse_filename
from mma.utils.similarity import score, sort_candidates


class RankingTests(unittest.TestCase):
    def test_versions(self):
        song = dict(title="Alive", artist="Example", duration=210)
        good = dict(title="Alive (Official Audio)", artist="Example", duration_seconds=209, video_id="ok")
        bad = [dict(good, video_id=str(i), **changes) for i, changes in enumerate([
            dict(title="Alive (Live)"), dict(title="Alive Remix"), dict(title="Alive Cover"),
            dict(artist="Another"), dict(duration_seconds=300), dict(title="Alive Again")
        ])]
        results = sort_candidates(song, bad + [good, good])
        self.assertEqual(results[0]["video_id"], "ok")
        self.assertEqual(len(results), 7)
        self.assertTrue(all(row["confidence"] < 95 for row in results[1:]))
        self.assertLess(score(dict(song, artist=None), good)["confidence"], 80)
        live = dict(song, title="Alive (Live)")
        self.assertGreater(score(live, bad[0])["confidence"], score(live, good)["confidence"])

    def test_catalog_remaster(self):
        local = dict(title="Here Comes The Sun", artist="The Beatles", duration=186)
        result = dict(title="Here Comes The Sun (Remastered 2009)", artist="The Beatles",
                      duration_seconds=186, type="song")
        self.assertEqual(score(local, result)["confidence"], 97)
        self.assertLess(score(dict(local, duration=None), result)["confidence"], 95)

    def test_soundtrack(self):
        local = dict(title="01 - Song Name - Songspk.LINK", artist="K.K.", duration=210,
                     album="Film Name (2012)")
        result = dict(title='Song Name (From "Film Name")', artist="Composer, KK",
                      duration_seconds=211, type="song")
        self.assertGreaterEqual(score(local, result)["confidence"], 95)
        self.assertLess(score(dict(local, artist="www.Audio.PK"), result)["confidence"], 80)
        self.assertLess(score(dict(local, album="Other"), result)["confidence"], 80)

    def test_catalog_priority(self):
        from mma.providers.youtube_music_provider import media_type
        self.assertEqual(media_type("MUSIC_VIDEO_TYPE_ATV"), "song")
        self.assertEqual(media_type("MUSIC_VIDEO_TYPE_OMV"), "video")
        self.assertIsNone(media_type("unrecognized"))
        local = dict(title="Example", artist="Artist")
        video = dict(local, video_id="v", type="video")
        audio = dict(local, title="Example (Remastered)", video_id="a", type="song")
        ranked = sort_candidates(local, [video, audio])
        self.assertEqual([r["video_id"] for r in ranked], ["a", "v"])

    def test_filename(self):
        self.assertEqual(parse_filename("02_Artist_-_Track_Name_320kbps"), ("Artist", "Track Name"))
        self.assertEqual(parse_filename("1999"), (None, "1999"))
