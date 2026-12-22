"""Exercise the live local site and two-photo composition endpoint."""
import base64
from pathlib import Path
import sys
import threading
from unittest.mock import patch

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from http.server import ThreadingHTTPServer
import server as app

server = ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
app.PORT = server.server_port
app.ORIGINS = {'null', f'http://127.0.0.1:{server.server_port}', f'http://localhost:{server.server_port}'}
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
url = f'http://127.0.0.1:{server.server_port}'
health = requests.get(url + '/health', timeout=8)
health.raise_for_status()
print('health', health.json()['build'])
home = requests.get(url + '/', timeout=8)
home.raise_for_status()
print('home', len(home.content), 'home section:', b'id="home"' in home.content)
for asset in ('/extra-face.js', '/extra-face.css', '/face-renderer.js'):
    loaded = requests.get(url + asset, timeout=8)
    loaded.raise_for_status()
    print('asset', asset, loaded.status_code)
assert requests.get(url + '/hand-tracking.js', timeout=8).status_code == 404
photos = [
    ROOT / 'data/open_images/images/validation/4fddfe2560cf0975.jpg',
    ROOT / 'data/open_images/images/validation/115ef722923602a8.jpg',
]
images = ['data:image/jpeg;base64,' + base64.b64encode(photo.read_bytes()).decode('ascii') for photo in photos]
response = requests.post(url + '/compose-image', json={'images': images, 'prompt': 'Put the car on top of the house'}, timeout=60)
print('compose HTTP', response.status_code)
response.raise_for_status()
result = response.json()
print('provider', result['provider'], 'bytes', len(base64.b64decode(result['image'].split(',', 1)[1])))
assert result['image'].startswith('data:image/')
with patch.object(app.requests, 'post', side_effect=requests.ConnectionError('offline')):
    answer = requests.Session().post(url + '/chat', json={'message': 'Who is on the team?'}, timeout=12)
    answer.raise_for_status()
    assert answer.json()['provider'] == 'local_guide'
    print('chat fallback', answer.status_code)
server.shutdown()
server.server_close()
