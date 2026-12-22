"""Mocked provider routing. No live uploads and no real credentials are printed."""
import base64
import json
from urllib.parse import urlsplit
from unittest.mock import patch
import requests
import server as bridge

IMAGE = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aS3sAAAAASUVORK5CYII=')
DATA_URL = 'data:image/png;base64,' + base64.b64encode(IMAGE).decode()
SEARCHAPI = 'test-searchapi-key'
SERPAPI = 'test-serpapi-key'
FREEIMAGE = 'test-freeimage-key'
REAL_SECRETS = [bridge.model.api1, bridge.model.api2, bridge.os.environ.get('SERPAPI_API_KEY', '')]


class Response:
    def __init__(self, data, status=200):
        self.data = data
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            error = requests.HTTPError('provider failed')
            error.response = self
            raise error

    def json(self):
        return self.data

    @property
    def content(self):
        return self.data if isinstance(self.data, (bytes, bytearray)) else b''


def payload(provider, mode):
    return {'image': DATA_URL, 'consent': True, 'mode': mode, 'provider': provider}


def use_keys(searchapi=SEARCHAPI, serpapi=SERPAPI, freeimage=FREEIMAGE):
    bridge.model.api1 = searchapi
    bridge.model.api2 = freeimage
    bridge.os.environ['SERPAPI_API_KEY'] = serpapi
    bridge.os.environ['SEARCHAPI_API_KEY'] = searchapi
    bridge.os.environ['FREEIMAGE_HOST_API_KEY'] = freeimage


def assert_clean(result):
    body = json.dumps(result)
    for secret in (SEARCHAPI, SERPAPI, FREEIMAGE, bridge.model.api1, bridge.model.api2, *REAL_SECRETS):
        if secret:
            assert secret not in body
    assert 'api_key' not in body
    row = result['results'][0]
    for field in ('title', 'source_name', 'source_page', 'thumbnail_url', 'media_url', 'image_candidates'):
        assert field in row
    assert row['thumbnail_url'].startswith('https://')
    assert row['media_url'].startswith('https://')


def run():
    calls = []

    def upload(url, **kw):
        assert urlsplit(url).netloc == 'freeimage.host'
        assert kw['data']['key'] == bridge.model.api2
        assert kw['data']['action'] == 'upload'
        calls.append('upload')
        return Response({'status_code': 200, 'image': {'url': 'https://example.com/query.png'}})

    def get(url, **kw):
        host = urlsplit(url).netloc
        calls.append(host)
        params = kw.get('params') or {}
        if host == 'serpapi.com':
            assert url == 'https://serpapi.com/search'
            assert params['engine'] == 'google_lens'
            assert params['type'] == 'visual_matches'
            assert params['url'].startswith('https://')
            assert params['api_key'] == SERPAPI
            assert set(params) == {'engine', 'type', 'url', 'api_key'}
            assert 'Authorization' not in (kw.get('headers') or {})
            if kw.get('fail'):
                return Response({'error': 'forced'}, status=500)
            return Response({'visual_matches': [{
                'title': 'Serp match', 'link': 'https://example.com/serp-page',
                'source': 'Serp Source', 'thumbnail': 'https://example.com/serp-thumb.jpg',
                'image': 'https://example.com/serp-full.jpg'}]})
        if host == 'www.searchapi.io':
            assert url == 'https://www.searchapi.io/api/v1/search'
            assert kw['headers']['Authorization'] == 'Bearer ' + SEARCHAPI
            assert params == {'engine': 'google_lens', 'search_type': 'visual_matches', 'url': params['url']}
            assert 'api_key' not in params
            return Response({'visual_matches': [{
                'title': 'SearchAPI match', 'link': 'https://example.com/searchapi-page',
                'source': 'SearchAPI Source', 'thumbnail': 'https://example.com/searchapi-thumb.jpg',
                'image': {'link': 'https://example.com/searchapi-full.jpg'}}]})
        raise AssertionError(host)

    use_keys()
    with patch.object(bridge.model.requests, 'post', side_effect=upload), \
            patch.object(bridge.model.requests, 'get', side_effect=get), \
            patch.object(bridge.requests, 'get', side_effect=get):
        calls.clear()
        serp_full = bridge.search(payload('serpapi', 'full'))
        assert calls == ['upload', 'serpapi.com']
        assert serp_full['provider'] == 'serpapi' and serp_full['mode'] == 'full'
        assert serp_full['results'][0]['media_url'] == 'https://example.com/serp-full.jpg'
        assert_clean(serp_full)

        calls.clear()
        search_full = bridge.search(payload('searchapi', 'full'))
        assert calls == ['upload', 'www.searchapi.io']
        assert search_full['provider'] == 'searchapi' and search_full['mode'] == 'full'
        assert search_full['model'] == 'echo_lenz_simple.py'
        assert search_full['results'][0]['media_url'] == 'https://example.com/searchapi-full.jpg'
        assert_clean(search_full)

        calls.clear()
        serp_region = bridge.search(payload('serpapi', 'region'))
        assert calls == ['upload', 'serpapi.com']
        assert serp_region['provider'] == 'serpapi' and serp_region['mode'] == 'region'
        assert_clean(serp_region)

        calls.clear()
        search_region = bridge.search(payload('searchapi', 'region'))
        assert calls == ['upload', 'www.searchapi.io']
        assert search_region['provider'] == 'searchapi' and search_region['mode'] == 'region'
        assert_clean(search_region)

        def fail_serp(url, **kw):
            host = urlsplit(url).netloc
            calls.append(host)
            if host == 'serpapi.com':
                failed = Response({'error': 'down'}, status=502)
                failed.raise_for_status()
            return get(url, **kw)
        with patch.object(bridge.requests, 'get', side_effect=fail_serp):
            calls.clear()
            fallback = bridge.search(payload('serpapi', 'full'))
            assert fallback['provider'] == 'searchapi'
            assert calls[0] == 'upload'
            assert 'serpapi.com' in calls and 'www.searchapi.io' in calls

        def fail_searchapi(url, **kw):
            host = urlsplit(url).netloc
            calls.append(host)
            if host == 'www.searchapi.io':
                failed = Response({'error': 'down'}, status=401)
                failed.raise_for_status()
            return get(url, **kw)
        with patch.object(bridge.model.requests, 'get', side_effect=fail_searchapi):
            calls.clear()
            fallback = bridge.search(payload('searchapi', 'full'))
            assert fallback['provider'] == 'serpapi'
            assert calls[0] == 'upload'
            assert 'www.searchapi.io' in calls and 'serpapi.com' in calls

        use_keys(searchapi='')
        calls.clear()
        only_serp = bridge.search(payload('serpapi', 'full'))
        assert only_serp['provider'] == 'serpapi'
        assert calls == ['upload', 'serpapi.com']
        switched = bridge.search(payload('searchapi', 'full'))
        assert switched['provider'] == 'serpapi'
        assert calls == ['upload', 'serpapi.com', 'upload', 'serpapi.com']

        use_keys(serpapi='')
        calls.clear()
        only_search = bridge.search(payload('searchapi', 'region'))
        assert only_search['provider'] == 'searchapi' and only_search['mode'] == 'region'
        assert calls == ['upload', 'www.searchapi.io']
        switched = bridge.search(payload('serpapi', 'full'))
        assert switched['provider'] == 'searchapi'
        assert 'serpapi.com' not in calls

        use_keys()
        calls.clear()
        omitted = bridge.search({'image': DATA_URL, 'consent': True, 'mode': 'full'})
        assert omitted['provider'] == 'searchapi'
        assert calls == ['upload', 'www.searchapi.io']

    print('PASS: mocked SerpApi and SearchAPI routing, both failover directions, missing keys, result shape.')


def reset_random_deck():
    bridge._random_topics_left = []
    bridge._last_random_topic = None
    bridge._last_random_hash = None
    bridge._shown_random_hashes = set()
    bridge._known_public_images = {}


def run_random_collection():
    topics = bridge._RANDOM_TOPICS
    assert topics == [topic for group in bridge._RANDOM_GROUPS for topic in group]
    assert len(topics) == 40
    assert list(range(40)) == list(range(len(topics)))
    by_topic = {topic: index for index, topic in enumerate(topics)}

    def jpeg_for(index):
        return b'\xff\xd8\xff' + bytes((index, 0)) + b'\xd9'

    def discover(url, **kw):
        host = urlsplit(url).netloc
        assert host != 'serpapi.com'
        if host == 'www.searchapi.io':
            params = kw.get('params') or {}
            assert params.get('engine') == 'google_images'
            assert params.get('safe') == 'active'
            assert 'api_key' not in params
            topic = params.get('q')
            index = by_topic[topic]
            thumb = f'https://encrypted-tbn0.gstatic.com/images?q=tbn:{index}'
            return Response({'images': [{
                'title': topic, 'thumbnail': thumb,
                'original': {'link': f'https://example.com/original-{index}.jpg'},
                'source': {'name': 'Example', 'link': 'https://example.com/page'}}]})
        if host == 'encrypted-tbn0.gstatic.com':
            index = int(url.rsplit(':', 1)[-1])
            return Response(jpeg_for(index))
        raise AssertionError(host)

    def draw_cycle():
        reset_random_deck()
        bridge.random.seed(7)
        chosen = []
        images = []
        for _ in range(40):
            photo = bridge.random_photo()
            chosen.append(by_topic[photo['title']])
            images.append(photo['image'])
            assert photo['image'].startswith('data:image/jpeg;base64,')
        assert sorted(chosen) == list(range(40))
        return chosen, images

    with patch.object(bridge.requests, 'get', side_effect=discover), \
            patch.object(bridge, '_serpapi_key', return_value=''):
        first_order, first_images = draw_cycle()
        second_order, second_images = draw_cycle()
    assert first_order == second_order
    assert first_images == second_images

    image = first_images[0]
    lens_urls = []
    hosts = []

    def lens(url, **kw):
        host = urlsplit(url).netloc
        hosts.append(host)
        params = kw.get('params') or {}
        lens_urls.append(params.get('url'))
        if host == 'serpapi.com':
            assert params['engine'] == 'google_lens' and params['type'] == 'visual_matches'
            assert params['api_key'] == SERPAPI
            return Response({'visual_matches': [{
                'title': 'Serp match', 'link': 'https://example.com/serp-page',
                'source': 'Serp Source', 'thumbnail': 'https://example.com/serp-thumb.jpg',
                'image': 'https://example.com/serp-full.jpg'}]})
        if host == 'www.searchapi.io':
            assert params == {'engine': 'google_lens', 'search_type': 'visual_matches', 'url': params['url']}
            assert kw['headers']['Authorization'] == 'Bearer ' + SEARCHAPI
            return Response({'visual_matches': [{
                'title': 'SearchAPI match', 'link': 'https://example.com/searchapi-page',
                'source': 'SearchAPI Source', 'thumbnail': 'https://example.com/searchapi-thumb.jpg',
                'image': {'link': 'https://example.com/searchapi-full.jpg'}}]})
        raise AssertionError(host)

    use_keys()
    with patch.object(bridge.requests, 'get', side_effect=lens), \
            patch.object(bridge.model.requests, 'get', side_effect=lens):
        serp = bridge.search({'image': image, 'consent': True, 'mode': 'full', 'provider': 'serpapi'})
        search = bridge.search({'image': image, 'consent': True, 'mode': 'full', 'provider': 'searchapi'})
    assert lens_urls[0] == lens_urls[1]
    assert hosts == ['serpapi.com', 'www.searchapi.io']
    assert serp['provider'] == 'serpapi' and search['provider'] == 'searchapi'
    assert_clean(serp)
    assert_clean(search)
    print('PASS: shared 40-image deck, indices 0-39, provider follows the selection.')


if __name__ == '__main__':
    bridge.os.environ['UPLOAD_PROVIDER'] = 'freeimage'
    run()
    bridge.os.environ['UPLOAD_PROVIDER'] = 'ephemeral'
    run_random_collection()
