import io
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'models'))
import face_traits as ft


class PhotoCacheTests(unittest.TestCase):
    def setUp(self):
        ft._PHOTO_CACHE.clear()
        out=io.BytesIO()
        Image.new('RGB',(24,24),'blue').save(out,'JPEG')
        self.raw=out.getvalue()

    def tearDown(self):
        ft._PHOTO_CACHE.clear()

    def test_repeated_photo_download_is_reused_and_expires(self):
        download=Mock(return_value=self.raw)
        with patch.object(ft.time,'monotonic',return_value=100):
            self.assertEqual(ft.cached_photo(['https://example.com/photo'],download),self.raw)
            ft.cached_photo(['https://example.com/photo'],download)
        self.assertEqual(download.call_count,1)
        with patch.object(ft.time,'monotonic',return_value=281):
            ft.cached_photo(['https://example.com/photo'],download)
        self.assertEqual(download.call_count,2)

    def test_corrupt_download_is_not_cached(self):
        download=Mock(side_effect=[b'broken',self.raw])
        with self.assertRaises(Exception):
            ft.cached_photo(['https://example.com/photo'],download)
        self.assertEqual(ft.cached_photo(['https://example.com/photo'],download),self.raw)
        self.assertEqual(download.call_count,2)

    def test_cache_obeys_byte_limit(self):
        download=Mock(return_value=self.raw)
        with patch.object(ft,'_PHOTO_CACHE_BYTES',len(self.raw)):
            ft.cached_photo(['https://example.com/first'],download)
            ft.cached_photo(['https://example.com/second'],download)
        self.assertEqual(len(ft._PHOTO_CACHE),1)
        self.assertIn(('https://example.com/second',),ft._PHOTO_CACHE)


if __name__=='__main__':
    unittest.main()
