import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class QuotaTests(unittest.TestCase):
    def setUp(self):
        server._SEARCH_QUOTA_UNTIL.clear()
        self.keys = patch.dict(server.os.environ, {'SERPAPI_API_KEY': 'test-serp'})
        self.keys.start()
        self.key = patch.object(server.model, 'api1', 'test-search')
        self.key.start()

    def tearDown(self):
        self.keys.stop()
        self.key.stop()
        server._SEARCH_QUOTA_UNTIL.clear()

    def quota(self):
        response = server.requests.Response()
        response.status_code = 429
        return server.requests.HTTPError(response=response)

    def test_quota_skips_repeated_requests_and_expires(self):
        with patch.object(server.time, 'monotonic', return_value=100), patch.object(
                server, 'fetch_google_images', side_effect=self.quota()) as fetch:
            for _ in range(2):
                self.assertEqual(server._internet_text_results('bike', 'serpapi', 6)[2], 'provider_quota')
            self.assertEqual(fetch.call_count, 2)
        with patch.object(server.time, 'monotonic', return_value=401), patch.object(
                server, 'fetch_google_images', return_value=[{'title': 'bike'}]) as fetch:
            self.assertEqual(server.google_images_with_fallback('bike', 'serpapi')[1], 'serpapi')
            fetch.assert_called_once()

    def test_other_provider_still_works(self):
        server._record_search_quota('serpapi', self.quota())
        with patch.object(server, 'fetch_google_images', return_value=[{'title': 'bike'}]) as fetch:
            self.assertEqual(server.google_images_with_fallback('bike', 'serpapi')[1], 'searchapi')
            fetch.assert_called_once_with('bike', 'searchapi')

    def test_new_key_is_not_blocked(self):
        server._record_search_quota('serpapi', self.quota())
        with patch.dict(server.os.environ, {'SERPAPI_API_KEY': 'replacement'}):
            server._check_search_quota('serpapi')

    def test_all_blocked_avoids_caption_request(self):
        for provider in ('serpapi', 'searchapi'):
            server._record_search_quota(provider, self.quota())
        with patch.object(server.pollinations_vision, 'analyze') as analyze:
            with self.assertRaises(server.requests.HTTPError):
                server.description_search(b'photo', 'serpapi')
            analyze.assert_not_called()


if __name__ == '__main__':
    unittest.main()
