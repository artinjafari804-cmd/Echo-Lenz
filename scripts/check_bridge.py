"""Integration check: local HTTP uses the original model; providers are mocked."""
import base64
import json
import threading
import urllib.error
import urllib.request
from unittest.mock import patch
import server as bridge

image = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aS3sAAAAASUVORK5CYII=')
calls = []


class Response:
    def __init__(self, data): self.data = data
    def raise_for_status(self): pass
    def json(self): return self.data


def upload(url, **kw):
    assert url == 'https://die.wtf/api/upload'
    assert kw['data'] == image
    assert kw['params']['visibility'] == 'private'
    calls.append('upload')
    return Response({'success': True, 'url': 'https://f.die.wtf/query.png',
                     'key': 'query.png', 'deleteUrl': 'https://die.wtf/d/query.png?t=test-delete-token'})


def search(url, **kw):
    assert url == 'https://www.searchapi.io/api/v1/search'
    assert kw['headers']['Authorization'] == 'Bearer ' + bridge.model.api1
    assert kw['params'] == {'engine': 'google_lens', 'search_type': 'visual_matches', 'url': 'https://f.die.wtf/query.png'}
    calls.append('search')
    return Response({'visual_matches': [{'title': 'Match', 'thumbnail': 'https://example.com/thumb.jpg',
                                         'image': {'link': 'https://example.com/full.jpg'}}]})


def delete(url, **kw):
    assert url == 'https://die.wtf/api/files/query.png?t=test-delete-token'
    calls.append('delete')
    return Response({'success': True})


bridge.PORT = 0
httpd = bridge.create_server()
bridge.PORT = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{bridge.PORT}'


def send(payload):
    req = urllib.request.Request(base + '/search', data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=5) as response:
        return json.load(response)


try:
    with patch.object(bridge.model.requests, 'post', side_effect=upload), patch.object(bridge.model.requests, 'get', side_effect=search), patch.object(bridge.model.requests, 'delete', side_effect=delete):
        try:
            send({'consent': False})
            raise AssertionError('Consent gate missing')
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
        assert calls == []
        result = send({'image': 'data:image/png;base64,' + base64.b64encode(image).decode(), 'consent': True, 'mode': 'region'})
        assert calls == ['upload', 'search', 'delete']
        assert result['model'] == 'echo_lenz_simple.py' and result['mode'] == 'region'
        assert result['results'][0]['media_url'] == 'https://example.com/full.jpg'
        assert bridge.model.api1 not in json.dumps(result) and bridge.model.api2 not in json.dumps(result)
        try:
            urllib.request.urlopen(base + '/.env', timeout=5)
            raise AssertionError('Private file was served')
        except urllib.error.HTTPError as exc:
            assert exc.code == 404
    print('PASS: local HTTP -> temporary upload, Google Lens request, cleanup, consent, crop mode, image results, private-file protection. No external uploads.')
finally:
    httpd.shutdown()
    httpd.server_close()
