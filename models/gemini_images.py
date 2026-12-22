"""Direct Google image generation/editing; opt-in until live model verification."""
import base64
import io
import os
import re

import requests
from PIL import Image


def generate(prompt, images):
    key = (os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY')
           or os.environ.get('GEMINI_CAPTION_API_KEY') or '').strip()
    model = os.environ.get('GEMINI_IMAGE_MODEL', '').strip()
    if not key:
        raise ValueError('gemini_key_missing')
    if not re.fullmatch(r'gemini-[a-zA-Z0-9._-]+', model):
        raise ValueError('gemini_image_model_unconfigured')
    if not isinstance(images, list) or not 1 <= len(images) <= 4:
        raise ValueError('gemini_input_invalid')
    parts = [{'text': prompt}]
    allowed = {'image/jpeg', 'image/png', 'image/webp'}
    for image in images:
        if not isinstance(image, str) or ',' not in image:
            raise ValueError('gemini_input_invalid')
        prefix, encoded = image.split(',', 1)
        mime = prefix.removeprefix('data:').removesuffix(';base64')
        if prefix != 'data:' + mime + ';base64' or mime not in allowed:
            raise ValueError('gemini_input_invalid')
        try:
            raw = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise ValueError('gemini_input_invalid') from None
        if not 0 < len(raw) <= 15 * 1024 * 1024:
            raise ValueError('gemini_input_invalid')
        parts.append({'inline_data': {'mime_type': mime, 'data': encoded}})
    response = requests.post(
        f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
        headers={'x-goog-api-key': key},
        json={'contents': [{'role': 'user', 'parts': parts}],
              'generationConfig': {'responseModalities': ['TEXT', 'IMAGE']}},
        timeout=(8, 140))
    if not response.ok:
        raise ValueError('gemini_http_' + str(response.status_code))
    for candidate in response.json().get('candidates', []):
        for part in candidate.get('content', {}).get('parts', []):
            if part.get('thought'):
                continue
            data = part.get('inlineData') or part.get('inline_data') or {}
            encoded = data.get('data')
            if not isinstance(encoded, str):
                continue
            try:
                raw = base64.b64decode(encoded, validate=True)
                if not 0 < len(raw) <= 15 * 1024 * 1024:
                    raise ValueError('gemini_output_invalid')
                with Image.open(io.BytesIO(raw)) as opened:
                    mime = Image.MIME.get(opened.format)
                    opened.verify()
                if mime not in allowed:
                    raise ValueError('gemini_output_invalid')
            except (OSError, ValueError):
                raise ValueError('gemini_output_invalid') from None
            return {'image': f'data:{mime};base64,{encoded}', 'mime': mime,
                    'provider': 'gemini', 'model': model}
    raise ValueError('gemini_no_image_returned')
