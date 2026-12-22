"""Caption routing checks. Never prints credentials."""
import base64
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import server

FAKE = 'caption-test-key'
OR_FAKE = 'or-test-token'
CF_ACCOUNT = 'cf-test-account'
CF_TOKEN = 'cf-test-token'
CF_MODEL = '@cf/moondream/moondream3.1-9B-A2B'
REAL = os.environ.get('GEMINI_CAPTION_API_KEY', '')
REAL_OR = os.environ.get('OPENROUTER_API_KEY', '')
REAL_CF_ACCOUNT = os.environ.get('CLOUDFLARE_ACCOUNT_ID', '')
REAL_CF_TOKEN = os.environ.get('CLOUDFLARE_API_TOKEN', '')


def jpeg(tag):
    return b'\xff\xd8\xff' + tag


def data_url(raw):
    return 'data:image/jpeg;base64,' + base64.b64encode(raw).decode()


class Response:
    def __init__(self, data, status=200, url='https://cdn.example/a.jpg'):
        self._data = data
        self.status_code = status
        self.url = url
        self.content = data if isinstance(data, bytes) else b''

    def raise_for_status(self):
        if self.status_code >= 400:
            err = server.requests.HTTPError('fail')
            err.response = self
            raise err

    def json(self):
        if isinstance(self._data, dict):
            return self._data
        raise ValueError('not json')

    def iter_content(self, size=65536):
        raw = self.content
        for start in range(0, len(raw), size):
            yield raw[start:start + size]


def prompt_of(call):
    return call['json']['contents'][0]['parts'][1]['text']


def image_of(call):
    return base64.b64decode(call['json']['contents'][0]['parts'][0]['inline_data']['data'])


def or_calls(calls):
    return [item for item in calls['post'] if isinstance(item, dict) and 'openrouter.ai' in item['url']]


def cf_calls(calls):
    return [item for item in calls['post'] if isinstance(item, dict) and 'api.cloudflare.com' in item['url']]


def gemini_calls(calls):
    return [item for item in calls['post'] if 'generativelanguage.googleapis.com' in item['url']]


def or_image(call):
    return base64.b64decode(call['json']['messages'][0]['content'][1]['image_url']['url'].split(',', 1)[1])


def or_prompt(call):
    return call['json']['messages'][0]['content'][0]['text']


def assert_free_model(call):
    model = call['json']['model']
    assert model == 'nvidia/nemotron-3.5-super-vl:free'
    assert model.endswith(':free')
    assert 'models' not in call['json']
    assert call['url'] == 'https://openrouter.ai/api/v1/chat/completions'


def assert_cloudflare(call, raw):
    assert call['url'] == f'https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT}/ai/run/{CF_MODEL}'
    assert call['json']['task'] == 'caption'
    assert call['json']['caption_length'] == 'short'
    assert call['json']['stream'] is True
    assert 'model' not in call['json']
    assert call['headers']['Authorization'] == 'Bearer ' + CF_TOKEN
    encoded = call['json']['image'].split(',', 1)[1]
    assert base64.b64decode(encoded) == raw


def clear_cloudflare():
    os.environ['CLOUDFLARE_ACCOUNT_ID'] = ''
    os.environ['CLOUDFLARE_API_TOKEN'] = ''


def use_cloudflare():
    os.environ['CLOUDFLARE_ACCOUNT_ID'] = CF_ACCOUNT
    os.environ['CLOUDFLARE_API_TOKEN'] = CF_TOKEN


def run():
    os.environ['GEMINI_CAPTION_API_KEY'] = FAKE
    os.environ['OPENROUTER_API_KEY'] = OR_FAKE
    clear_cloudflare()
    calls = {'get': [], 'post': []}
    images = {
        'https://cdn.example/one.jpg': jpeg(b'ONE'),
        'https://cdn.example/two.jpg': jpeg(b'TWO'),
    }

    def fake_get(url, timeout=None, allow_redirects=True, stream=True):
        calls['get'].append(url)
        if url not in images:
            return Response(b'', status=404, url=url)
        return Response(images[url], url=url)

    def fake_post(url, headers=None, json=None, timeout=None):
        calls['post'].append({'url': url, 'headers': dict(headers or {}), 'json': json})
        raw = base64.b64decode(json['contents'][0]['parts'][0]['inline_data']['data'])
        if raw.endswith(b'ONE') or raw.endswith(b'FULL'):
            word = 'first'
        elif raw.endswith(b'TWO') or raw.endswith(b'CROP'):
            word = 'second'
        else:
            word = 'plain'
        return Response({'candidates': [{'content': {'parts': [
            {'thought': True, 'text': 'hidden reasoning'},
            {'text': f'A {word} subject with visible detail.'},
        ]}}]})

    server.requests.get = fake_get
    server.requests.post = fake_post
    full, crop = jpeg(b'FULL'), jpeg(b'CROP')
    full_result = server.caption({'image': data_url(full), 'scope': 'full'})
    crop_result = server.caption({'image': data_url(crop), 'scope': 'region'})
    assert full_result['caption'] == 'A first subject with visible detail.'
    assert crop_result['caption'] == 'A second subject with visible detail.'
    assert image_of(calls['post'][0]) == full
    assert image_of(calls['post'][1]) == crop
    assert 'selected image region' not in prompt_of(calls['post'][0])
    assert 'selected image region' in prompt_of(calls['post'][1])
    assert 'http' not in prompt_of(calls['post'][0]).lower()
    server.caption({'image': data_url(full), 'scope': 'full', 'language': 'fr'})
    assert 'Use natural French.' in prompt_of(calls['post'][-1])

    one = server.caption({'url': 'https://cdn.example/one.jpg', 'title': 'Red vintage sports car'})
    two = server.caption({'url': 'https://cdn.example/two.jpg', 'title': 'Blue bicycle'})
    assert one['caption'] != two['caption']
    assert calls['get'] == ['https://cdn.example/one.jpg', 'https://cdn.example/two.jpg']
    assert 'Red vintage sports car' not in prompt_of(calls['post'][-2])
    assert 'Blue bicycle' not in prompt_of(calls['post'][-1])
    assert 'cdn.example' not in prompt_of(calls['post'][-1])
    assert calls['post'][-1]['headers']['x-goog-api-key'] == FAKE
    assert 'generativelanguage.googleapis.com' in calls['post'][-1]['url']
    assert calls['post'][-1]['url'].endswith('/models/gemini-3.5-flash:generateContent')
    assert or_calls(calls) == []
    assert cf_calls(calls) == []

    before_invalid = len(calls['post'])
    blocked = server.caption({'url': 'https://127.0.0.1/secret.jpg'})
    assert blocked['caption'] is None and blocked['fallback'] is True and blocked['reason'] == 'invalid_image'
    assert len(calls['post']) == before_invalid
    assert all('127.0.0.1' not in item for item in calls['get'])
    assert server.caption({'url': 'http://cdn.example/one.jpg'})['fallback'] is True

    before = len(calls['post'])
    os.environ['GEMINI_CAPTION_API_KEY'] = ''
    os.environ['OPENROUTER_API_KEY'] = ''
    clear_cloudflare()
    assert server.caption({'image': data_url(full)}) == {'caption': None, 'fallback': True}
    assert len(calls['post']) == before

    os.environ['OPENROUTER_API_KEY'] = OR_FAKE
    skipped = {'post': []}

    def skip_gemini_post(url, headers=None, json=None, timeout=None):
        skipped['post'].append({'url': url, 'headers': dict(headers or {}), 'json': json})
        return Response({'choices': [{'message': {'content': 'A plain subject with visible detail.'}}]})

    server.requests.post = skip_gemini_post
    skipped_gemini = server.caption({'image': data_url(full), 'scope': 'full'})
    assert skipped_gemini['caption'] == 'A plain subject with visible detail.'
    assert len(skipped['post']) == 1
    assert skipped['post'][0]['url'] == 'https://openrouter.ai/api/v1/chat/completions'
    assert or_image(skipped['post'][0]) == full
    assert_free_model(skipped['post'][0])

    os.environ['GEMINI_CAPTION_API_KEY'] = FAKE
    os.environ['OPENROUTER_API_KEY'] = ''
    clear_cloudflare()
    quota_only = {'post': []}

    def quota_post(url, headers=None, json=None, timeout=None):
        quota_only['post'].append(url)
        return Response({'error': {'message': 'quota'}}, status=429)

    server.requests.post = quota_post
    missing_or = server.caption({'image': data_url(full), 'scope': 'full'})
    assert missing_or['reason'] == 'rate_limit' and 'exhausted' not in missing_or
    assert all('openrouter.ai' not in url and 'api.cloudflare.com' not in url for url in quota_only['post'])

    os.environ['OPENROUTER_API_KEY'] = OR_FAKE
    clear_cloudflare()
    routed = {'post': []}

    def route_post(url, headers=None, json=None, timeout=None):
        routed['post'].append({'url': url, 'headers': dict(headers or {}), 'json': json})
        if 'generativelanguage.googleapis.com' in url:
            if json and 'CROP' in base64.b64decode(json['contents'][0]['parts'][0]['inline_data']['data']).decode('latin1'):
                return Response({'error': {'message': 'slow'}}, status=504)
            return Response({'error': {'message': 'quota'}}, status=429)
        word = 'crop' if 'selected image region' in or_prompt({'json': json}) else 'full'
        return Response({'choices': [{'message': {'content': f'A {word} subject with visible detail.'}}]})

    server.requests.post = route_post
    limited = server.caption({'image': data_url(full), 'scope': 'full', 'title': 'Red vintage sports car'})
    assert limited['caption'] == 'A full subject with visible detail.'
    assert len(gemini_calls(routed)) == 1 and len(or_calls(routed)) == 1
    assert or_image(or_calls(routed)[0]) == full
    assert 'Red vintage sports car' not in or_prompt(or_calls(routed)[0])
    assert_free_model(or_calls(routed)[0])
    assert or_calls(routed)[0]['headers']['Authorization'] == 'Bearer ' + OR_FAKE

    timed = {'post': []}

    def timeout_post(url, headers=None, json=None, timeout=None):
        timed['post'].append({'url': url, 'json': json})
        if 'generativelanguage.googleapis.com' in url:
            raise server.requests.Timeout('slow')
        return Response({'choices': [{'message': {'content': 'A blue square with no other objects.'}}]})

    server.requests.post = timeout_post
    region = server.caption({'image': data_url(crop), 'scope': 'region'})
    assert region['caption'] == 'A blue square with no other objects.'
    assert len(timed['post']) == 2 and timed['post'][1]['url'] == 'https://openrouter.ai/api/v1/chat/completions'
    assert or_image(timed['post'][1]) == crop
    assert 'selected image region' in or_prompt(timed['post'][1])
    assert_free_model(timed['post'][1])

    temporary = {'post': []}

    def temporary_post(url, headers=None, json=None, timeout=None):
        temporary['post'].append({'url': url, 'json': json})
        if 'generativelanguage.googleapis.com' in url:
            return Response({'error': {'message': 'unavailable'}}, status=503)
        return Response({'choices': [{'message': {'content': 'A green circle centered on a white field.'}}]})

    server.requests.post = temporary_post
    outage = server.caption({'image': data_url(full), 'scope': 'full'})
    assert outage['caption'] == 'A green circle centered on a white field.'
    assert len(temporary['post']) == 2
    assert_free_model(temporary['post'][1])

    both = {'post': []}

    def both_post(url, headers=None, json=None, timeout=None):
        both['post'].append({'url': url, 'headers': dict(headers or {})})
        status = 429 if 'generativelanguage.googleapis.com' in url else 402
        return Response({'error': {'message': 'unavailable'}}, status=status)

    clear_cloudflare()
    server.requests.post = both_post
    failed = server.caption({'image': data_url(full), 'scope': 'full'})
    assert failed['caption'] is None and failed['fallback'] is True and failed['exhausted'] is True
    assert len(both['post']) == 2
    assert sum(item['url'] == 'https://openrouter.ai/api/v1/chat/completions' for item in both['post']) == 1

    use_cloudflare()
    chain = {'post': []}

    def chain_post(url, headers=None, json=None, timeout=None):
        chain['post'].append({'url': url, 'headers': dict(headers or {}), 'json': json})
        if 'generativelanguage.googleapis.com' in url:
            return Response({'error': {'message': 'quota'}}, status=429)
        if 'openrouter.ai' in url:
            return Response({'error': {'message': 'unavailable'}}, status=503)
        return Response({'success': True, 'result': {'caption': 'A solid red field with no other objects.'}})

    server.requests.post = chain_post
    cloud = server.caption({'image': data_url(full), 'scope': 'full', 'title': 'Red vintage sports car'})
    assert cloud['caption'] == 'A solid red field with no other objects.'
    assert len(gemini_calls(chain)) == 1 and len(or_calls(chain)) == 1 and len(cf_calls(chain)) == 1
    assert image_of(gemini_calls(chain)[0]) == full
    assert or_image(or_calls(chain)[0]) == full
    assert_free_model(or_calls(chain)[0])
    assert_cloudflare(cf_calls(chain)[0], full)
    assert 'Red vintage sports car' not in str(cf_calls(chain)[0]['json'])
    assert 'cdn.example' not in str(cf_calls(chain)[0]['json'])

    os.environ['OPENROUTER_API_KEY'] = ''
    skipped_or = {'post': []}

    def skip_openrouter_post(url, headers=None, json=None, timeout=None):
        skipped_or['post'].append({'url': url, 'headers': dict(headers or {}), 'json': json})
        if 'generativelanguage.googleapis.com' in url:
            return Response({'error': {'message': 'quota'}}, status=429)
        return Response({'success': True, 'result': {'caption': 'A green circle centered on a white field.'}})

    server.requests.post = skip_openrouter_post
    skipped_router = server.caption({'image': data_url(crop), 'scope': 'region'})
    assert skipped_router['caption'] == 'A green circle centered on a white field.'
    assert len(skipped_or['post']) == 2
    assert all('openrouter.ai' not in item['url'] for item in skipped_or['post'])
    assert_cloudflare(skipped_or['post'][1], crop)

    os.environ['OPENROUTER_API_KEY'] = OR_FAKE
    exhausted = {'post': []}

    def exhausted_post(url, headers=None, json=None, timeout=None):
        exhausted['post'].append(url)
        if 'generativelanguage.googleapis.com' in url:
            return Response({'error': {'message': 'quota'}}, status=429)
        if 'openrouter.ai' in url:
            return Response({'error': {'message': 'paid'}}, status=402)
        return Response({'success': False, 'errors': [{'message': 'unavailable'}]}, status=503)

    server.requests.post = exhausted_post
    all_failed = server.caption({'image': data_url(full), 'scope': 'full'})
    assert all_failed['caption'] is None and all_failed['fallback'] is True and all_failed['exhausted'] is True
    assert len(exhausted['post']) == 3
    assert sum('api.cloudflare.com' in url for url in exhausted['post']) == 1
    assert sum(url.endswith('/ai/run/' + CF_MODEL) for url in exhausted['post']) == 1

    clear_cloudflare()
    denied = {'post': []}

    def denied_post(url, headers=None, json=None, timeout=None):
        denied['post'].append({'url': url, 'json': json})
        if 'generativelanguage.googleapis.com' in url:
            return Response({'error': {'message': 'denied'}}, status=401)
        return Response({'choices': [{'message': {'content': 'A blue square with no other objects.'}}]})

    server.requests.post = denied_post
    unauthorized = server.caption({'image': data_url(full), 'scope': 'full'})
    assert unauthorized['caption'] == 'A blue square with no other objects.'
    assert len(denied['post']) == 2
    assert denied['post'][1]['url'] == 'https://openrouter.ai/api/v1/chat/completions'
    assert_free_model(denied['post'][1])

    invalid = {'post': []}

    def invalid_post(url, headers=None, json=None, timeout=None):
        invalid['post'].append(url)
        return Response({'error': {'message': 'bad image'}}, status=400)

    use_cloudflare()
    server.requests.post = invalid_post
    rejected = server.caption({'image': data_url(full), 'scope': 'full'})
    assert rejected['reason'] == 'invalid_image' and 'exhausted' not in rejected
    assert len(invalid['post']) == 1
    assert 'generativelanguage.googleapis.com' in invalid['post'][0]

    dumped = str(failed) + str(cloud) + str(all_failed) + str(unauthorized)
    assert FAKE not in dumped and OR_FAKE not in dumped and CF_TOKEN not in dumped and CF_ACCOUNT not in dumped
    if REAL:
        assert REAL not in dumped
    if REAL_OR:
        assert REAL_OR not in dumped
    if REAL_CF_TOKEN:
        assert REAL_CF_TOKEN not in dumped
    if REAL_CF_ACCOUNT:
        assert REAL_CF_ACCOUNT not in dumped
    assert os.environ.get('GEMINI_API_KEY', '') == ''
    streamed = (
        'data: {"chunk":{"caption":"A"}}\n'
        'data: {"chunk":{"caption":"A yellow square on a blue field."}}\n'
        'data: [DONE]\n'
    )
    assert server._cloudflare_stream_caption(streamed) == 'A yellow square on a blue field.'
    assert server._cloudflare_stream_caption('data: {"response":{"caption":"A red circle on white."}}') == 'A red circle on white.'
    print('caption_checks_passed')


if __name__ == '__main__':
    try:
        run()
    finally:
        if REAL:
            os.environ['GEMINI_CAPTION_API_KEY'] = REAL
        if REAL_OR:
            os.environ['OPENROUTER_API_KEY'] = REAL_OR
        if REAL_CF_ACCOUNT:
            os.environ['CLOUDFLARE_ACCOUNT_ID'] = REAL_CF_ACCOUNT
        if REAL_CF_TOKEN:
            os.environ['CLOUDFLARE_API_TOKEN'] = REAL_CF_TOKEN
