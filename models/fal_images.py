"""Server-only fal image generation. The API key never reaches the browser."""
import base64
import os
import time
from urllib.parse import urlsplit

import requests


class FalImageError(Exception):
    pass


def _image_data(url):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname not in {
        'v3.fal.media', 'v3b.fal.media', 'fal.media',
        'storage.googleapis.com', 'fal-cdn.batuhan.com',
    }:
        raise FalImageError('fal_output_url_invalid')
    response = requests.get(url, timeout=(8, 35), stream=True)
    response.raise_for_status()
    mime = response.headers.get('Content-Type', '').split(';')[0].lower()
    if mime not in ('image/png', 'image/jpeg', 'image/webp'):
        raise FalImageError('fal_output_not_image')
    chunks = []
    total = 0
    for chunk in response.iter_content(65536):
        total += len(chunk)
        if total > 15 * 1024 * 1024:
            raise FalImageError('fal_output_too_large')
        chunks.append(chunk)
    raw = b''.join(chunks)
    if not raw:
        raise FalImageError('fal_output_empty')
    return {'image': f'data:{mime};base64,{base64.b64encode(raw).decode("ascii")}', 'mime': mime}


def generate(model, prompt, image_urls=None):
    """Call only the two reviewed fal endpoints, with bounded waits and output."""
    if model not in ('fal-ai/flux-2-pro/edit', 'fal-ai/flux-2-pro'):
        raise FalImageError('fal_model_invalid')
    key = os.environ.get('FAL_KEY', '').strip()
    if not key:
        raise FalImageError('fal_key_missing')
    body = {'prompt': prompt, 'image_size': 'square_hd', 'output_format': 'jpeg'}
    if image_urls is not None:
        if not 1 <= len(image_urls) <= 4 or not all(
            isinstance(url, str) and url.startswith(('data:image/png;base64,', 'data:image/jpeg;base64,', 'data:image/webp;base64,'))
            for url in image_urls
        ):
            raise FalImageError('fal_input_invalid')
        body['image_urls'] = image_urls
    try:
        response = requests.post(
            'https://queue.fal.run/' + model,
            headers={'Authorization': 'Key ' + key, 'Content-Type': 'application/json'},
            json=body, timeout=(5, 30))
        if not response.ok:
            raise FalImageError('fal_http_' + str(response.status_code))
        submission = response.json()
        status_url = submission.get('status_url')
        result_url = submission.get('response_url')
        request_id = submission.get('request_id')
        expected = 'https://queue.fal.run/' + '/'.join(model.split('/')[:2]) + '/requests/' + str(request_id)
        if not isinstance(request_id, str) or not isinstance(status_url, str) or not isinstance(result_url, str) or status_url != expected + '/status' or result_url != expected:
            raise FalImageError('fal_queue_response_invalid')
        deadline = time.monotonic() + 145
        while time.monotonic() < deadline:
            state = requests.get(status_url, headers={'Authorization': 'Key ' + key}, timeout=(8, 15))
            if not state.ok:
                raise FalImageError('fal_status_http_' + str(state.status_code))
            status = state.json()
            if status.get('status') == 'COMPLETED':
                if status.get('error'):
                    raise FalImageError('fal_generation_failed')
                break
            time.sleep(2)
        else:
            raise FalImageError('fal_generation_timeout')
        result_response = requests.get(result_url, headers={'Authorization': 'Key ' + key}, timeout=(8, 20))
        if not result_response.ok:
            raise FalImageError('fal_result_http_' + str(result_response.status_code))
        output = result_response.json()
        images = output.get('images') or []
        url = images[0].get('url') if images and isinstance(images[0], dict) else None
        if not isinstance(url, str):
            raise FalImageError('fal_no_image')
        result = _image_data(url)
        result['provider'] = 'fal_flux_2_pro'
        return result
    except (requests.RequestException, ValueError, KeyError, IndexError) as exc:
        raise FalImageError('fal_request_failed') from exc
