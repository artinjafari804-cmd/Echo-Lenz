"""Private Pollinations image API bridge."""
import base64
import io
import os
import requests
import time
from PIL import Image


def generate(prompt, images=None, *, model=None):
    key = os.environ.get('POLLINATIONS_API_KEY', '').strip()
    if not key:
        raise ValueError('pollinations_key_missing')
    model = (model or os.environ.get('POLLINATIONS_IMAGE_MODEL', 'black-forest-labs/flux.2-klein-4b')).strip()
    body = {'model': model, 'prompt': prompt, 'n': 1,
            'size': '1024x1024', 'quality': 'high', 'response_format': 'b64_json'}
    if images:
        body['image'] = images
    began=time.monotonic()
    try:
        response = requests.post('https://gen.pollinations.ai/v1/images/generations',
            headers={'Authorization': 'Bearer ' + key}, json=body, timeout=(10, 145))
    except requests.ConnectionError:
        if time.monotonic()-began>15:raise
        time.sleep(1)
        response = requests.post('https://gen.pollinations.ai/v1/images/generations',
            headers={'Authorization': 'Bearer ' + key}, json=body, timeout=(10, 135))
    if not response.ok:
        raise ValueError('pollinations_http_' + str(response.status_code))
    data = response.json().get('data') or []
    encoded = data[0].get('b64_json') if data else None
    if not isinstance(encoded, str):
        raise ValueError('pollinations_empty_image')
    raw = base64.b64decode(encoded, validate=True)
    if not 0 < len(raw) <= 15 * 1024 * 1024:
        raise ValueError('pollinations_image_size')
    with Image.open(io.BytesIO(raw)) as image:
        image.verify()
        mime = Image.MIME.get(image.format, 'image/png')
    return {'image': f'data:{mime};base64,{encoded}', 'mime': mime, 'provider': 'pollinations', 'model': model}
