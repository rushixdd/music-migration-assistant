import unittest
from unittest.mock import Mock, patch

from requests import HTTPError, Response

from mma.providers.youtube_music_provider import RateLimit, ServiceError, call


from mma.services.match_service import search_ranked


class SearchTests(unittest.TestCase):
    def test_weak_audio_keeps_video_alternatives(self):
        api = Mock()
        audio = [{"title": "Different", "type": "song", "video_id": str(i)} for i in range(10)]
        video = {"title": "Request", "artist": "Band", "type": "video", "video_id": "v"}
        api.search.side_effect = [audio, [video, video]]
        rows = search_ranked(api, {"title":"Request", "artist":"Band"}, "Request")
        self.assertEqual(len(rows), 11)
        self.assertEqual(rows[0]["type"], "song")
        self.assertEqual(rows[-1]["video_id"], "v")
        api.search.assert_called_with("Request", videos_only=True)

    def test_good_music_needs_no_fallback(self):
        api = Mock()
        song = {"title":"Request", "artist":"Band"}
        api.search.return_value = [dict(song, video_id="one", type="song")]
        search_ranked(api, song, "Request")
        api.search.assert_called_once_with("Request")

    def test_limit_stops_fallback(self):
        api = Mock()
        api.search.side_effect = [[dict(video_id="one", title="Wrong", type="song")], RateLimit()]
        with self.assertRaises(RateLimit):
            search_ranked(api, {"title":"Request"}, "Request")


class RequestTests(unittest.TestCase):
    @patch("requests.Session.request")
    def test_browser_headers_on_json_requests(self, request):
        from mma.providers.youtube_music_provider import Session
        headers = {"Content-Encoding": "gzip", "X-YouTube-Client-Version": "old",
                   "cookie": "fake", "X-Goog-AuthUser": "0", "Authorization": "fake"}
        with Session() as session:
            session.post("https://music.youtube.com/", headers=headers, json={})
        self.assertEqual(request.call_args.kwargs["headers"],
                         {"cookie": "fake", "X-Goog-AuthUser": "0", "Authorization": "fake"})
        self.assertIn("Content-Encoding", headers)


    @patch("mma.providers.youtube_music_provider.sleep")
    def test_rate_limit(self, sleep):
        response = Response()
        response.status_code = 429
        request = Mock(side_effect=HTTPError("secret", response=response))
        with self.assertRaises(RateLimit) as error:
            call(request, read=True)
        self.assertNotIn("secret", str(error.exception))
        self.assertEqual(request.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_no_write_retry(self):
        request = Mock(side_effect=TimeoutError())
        with self.assertRaises(ServiceError):
            call(request)
        request.assert_called_once()
