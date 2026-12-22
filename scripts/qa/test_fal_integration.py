"""Checks fal request routing and safe server response without spending API credits."""
import base64
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import server


class Response:
    ok = True
    headers = {'Content-Type': 'image/jpeg'}
    def __init__(self, data=None):
        self.data = data or {}
    def json(self):
        return self.data
    def iter_content(self, size):
        yield b'\xff\xd8\xff\xd9'
    def raise_for_status(self):
        pass


def fake_post(url, headers, json, timeout):
    assert url == 'https://queue.fal.run/fal-ai/flux-2-pro/edit'
    assert headers['Authorization'].startswith('Key ')
    assert len(json['image_urls']) == 2
    assert 'car above the house' in json['prompt']
    root='https://queue.fal.run/fal-ai/flux-2-pro/requests/test-id'
    return Response({'request_id':'test-id','status_url':root+'/status','response_url':root})


def fake_get(url, **kwargs):
    if url.endswith('/status'):
        return Response({'status':'COMPLETED'})
    if 'queue.fal.run' in url:
        return Response({'images':[{'url':'https://v3b.fal.media/test.jpg'}]})
    return Response()


image = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xff\xd9').decode()
with patch.dict(server.os.environ, {'FAL_KEY': 'test-only', 'GEMINI_API_KEY': ''}), \
     patch.object(server.fal_images.requests, 'post', side_effect=fake_post), \
     patch.object(server.fal_images.requests, 'get', side_effect=fake_get):
    result = server.compose_image({'images': [image, image], 'prompt': 'Put the car above the house'})
assert result['provider'] == 'fal_flux_2_pro'
assert result['image'].startswith('data:image/jpeg;base64,')

features = {'gender':'woman','face':'oval','skin':'#d99c79','eyes':'almond','brows':'soft',
            'nose':'straight','mouth':'soft','hair':'long','hairColor':'#211b29'}
with patch.dict(server.os.environ, {'POLLINATIONS_API_KEY':''}), patch.object(server.fal_images, 'generate', return_value={'image': image, 'mime': 'image/jpeg', 'provider':'fal_flux_2_pro'}) as generate:
    portrait = server.face_portrait({'features': features})
assert portrait['provider'] == 'fal_flux_2_pro'
assert generate.call_args.args[0] == 'fal-ai/flux-2-pro/edit'
assert 'adult woman' in generate.call_args.args[1]
assert generate.call_args.args[2][0].startswith('data:image/png;base64,')
assert base64.b64decode(generate.call_args.args[2][0].split(',',1)[1]) == (ROOT/'site/assets/portrait-woman-hd.jpg').read_bytes()
features['gender']='man'
with patch.dict(server.os.environ, {'POLLINATIONS_API_KEY':''}), patch.object(server.fal_images, 'generate', return_value={'image':image}) as generate:
    server.face_portrait({'features':features})
assert base64.b64decode(generate.call_args.args[2][0].split(',',1)[1]) == (ROOT/'site/assets/portrait-man-hd.jpg').read_bytes()
print('fal composition and realistic portrait routes passed with mocked provider responses.')
