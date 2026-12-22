"""Jina CLIP v2 embeddings for Echo Lenz text-to-image search.

The local studio still compares color and structure in the browser. Those
features are not vectors from this model. This module stores a separate
collection, jina-clip-v2-1024, and never writes into another index.

Verified against the Jina API reference for ClipV2Request:
https://docs.jina.ai/api.md
https://jina.ai/models/jina-clip-v2/
"""
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import threading

import requests

MODEL = 'jina-clip-v2'
COLLECTION = 'jina-clip-v2-1024'
DIMENSIONS = 1024
ENDPOINT = 'https://api.jina.ai/v1/embeddings'
# Cosine cutoff for L2-normalized jina-clip-v2 vectors. Queries below this
# score do not receive filler images. Adjusted after live score checks when
# JINA_MIN_SCORE is unset; see docs/JINA_TEXT_IMAGE_SEARCH.md.
DEFAULT_MIN_SCORE = 0.22
_LOCK = threading.Lock()


def collection_dir():
    override = os.environ.get('JINA_COLLECTION_DIR', '').strip()
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / 'data' / 'jina-clip-v2'


def collection_file():
    return collection_dir() / 'collection.json'


def minimum_score():
    raw = os.environ.get('JINA_MIN_SCORE', '').strip()
    if not raw:
        return DEFAULT_MIN_SCORE
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_MIN_SCORE
    if not math.isfinite(value):
        return DEFAULT_MIN_SCORE
    return value


def _empty_collection():
    return {
        'version': 1,
        'collection': COLLECTION,
        'model': MODEL,
        'dimensions': DIMENSIONS,
        'normalized': True,
        'endpoint': ENDPOINT,
        'query_task': 'retrieval.query',
        'document_task': None,
        'items': [],
    }


def load_collection():
    path = collection_file()
    if not path.is_file():
        return _empty_collection()
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise ValueError('invalid_collection') from None
    if not isinstance(data, dict) or not isinstance(data.get('items'), list):
        raise ValueError('invalid_collection')
    if data.get('model') not in (None, MODEL) or data.get('dimensions') not in (None, DIMENSIONS):
        raise ValueError('dimension_mismatch')
    if data.get('collection') not in (None, COLLECTION):
        raise ValueError('dimension_mismatch')
    return data


def _vector_ok(values):
    if not isinstance(values, list) or len(values) != DIMENSIONS:
        return False
    return all(not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) for value in values)


def collection_status():
    data = load_collection()
    compatible = sum(1 for item in data['items'] if isinstance(item, dict) and _vector_ok(item.get('vector')))
    return {'items': len(data['items']), 'compatible': compatible, 'dimensions': DIMENSIONS, 'model': MODEL, 'collection': COLLECTION}


def _prepare_vector(values):
    if not isinstance(values, list) or len(values) != DIMENSIONS:
        raise ValueError('dimension_mismatch')
    vector = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError('invalid_embedding')
        vector.append(float(value))
    norm = math.sqrt(sum(value * value for value in vector))
    if norm < 1e-8:
        raise ValueError('invalid_embedding')
    if abs(norm - 1.0) > 0.02:
        vector = [value / norm for value in vector]
    return vector


def _api_key():
    key = os.environ.get('JINA_API_KEY', '').strip()
    if not key:
        raise ValueError('missing_jina_key')
    return key


def _embeddings(inputs, task=None):
    if not isinstance(inputs, list) or not inputs:
        raise ValueError('invalid_embedding')
    body = {
        'model': MODEL,
        'input': inputs,
        'embedding_type': 'float',
        'normalized': True,
        'dimensions': DIMENSIONS,
    }
    if task:
        body['task'] = task
    try:
        response = requests.post(
            ENDPOINT,
            headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + _api_key()},
            json=body,
            timeout=(12, 90),
        )
    except requests.Timeout:
        raise
    except requests.RequestException:
        raise ValueError('jina_unavailable') from None
    if response.status_code in (401, 403):
        raise ValueError('jina_unauthorized')
    if response.status_code == 429:
        raise ValueError('jina_quota')
    if response.status_code == 422:
        code = ''
        try:
            payload = response.json()
            if isinstance(payload, dict):
                code = str(payload.get('code') or '')[:80]
        except ValueError:
            code = ''
        print('Jina embedding was rejected.', response.status_code, code, flush=True)
        raise ValueError('jina_invalid_request')
    if response.status_code >= 400:
        print('Jina embedding request failed.', response.status_code, flush=True)
        raise ValueError('jina_unavailable')
    try:
        payload = response.json()
    except ValueError:
        raise ValueError('invalid_embedding') from None
    rows = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(rows, list) or len(rows) != len(inputs):
        raise ValueError('invalid_embedding')
    ordered = sorted(rows, key=lambda row: row.get('index', 0) if isinstance(row, dict) else 0)
    return [_prepare_vector(row.get('embedding') if isinstance(row, dict) else None) for row in ordered]


def embed_text(text):
    """Embed a search query. Clip v2 uses task=retrieval.query for queries."""
    if not isinstance(text, str):
        raise ValueError('empty_query')
    query = ' '.join(text.split())
    if not query:
        raise ValueError('empty_query')
    if len(query) > 500:
        raise ValueError('query_too_long')
    return _embeddings([{'text': query}], task='retrieval.query')[0]


def embed_image_bytes(raw):
    """Embed one document image. The document task is left unset, per ClipV2Request."""
    if not isinstance(raw, (bytes, bytearray)) or not raw.startswith(b'\xff\xd8\xff'):
        raise ValueError('invalid_image')
    if not 0 < len(raw) <= 8 * 1024 * 1024:
        raise ValueError('file_too_large')
    encoded = base64.b64encode(bytes(raw)).decode('ascii')
    return _embeddings([{'image': encoded}])[0]


def _save_collection(data):
    directory = collection_dir()
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / 'collection.json.tmp'
    temporary.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    os.replace(temporary, collection_file())


def index_image(raw, title, source_name='', source_page=''):
    """Add one JPEG to the versioned Jina collection. Existing vectors are kept."""
    if not isinstance(raw, (bytes, bytearray)) or not raw.startswith(b'\xff\xd8\xff'):
        raise ValueError('invalid_image')
    digest = hashlib.sha256(bytes(raw)).hexdigest()
    with _LOCK:
        data = load_collection()
        current = next((item for item in data['items'] if isinstance(item, dict) and item.get('id') == digest), None)
        if current and _vector_ok(current.get('vector')):
            return {'id': digest, 'indexed': False}
        vector = embed_image_bytes(raw)
        images = collection_dir() / 'images'
        images.mkdir(parents=True, exist_ok=True)
        (images / (digest + '.jpg')).write_bytes(bytes(raw))
        record = {
            'id': digest,
            'title': ' '.join(str(title or 'Indexed image').split())[:180],
            'source_name': ' '.join(str(source_name or '').split())[:120],
            'source_page': source_page if isinstance(source_page, str) and source_page.startswith('https://') else '',
            'vector': vector,
        }
        data['items'] = [item for item in data['items'] if not (isinstance(item, dict) and item.get('id') == digest)]
        data['items'].append(record)
        data.update({
            'version': 1, 'collection': COLLECTION, 'model': MODEL, 'dimensions': DIMENSIONS,
            'normalized': True, 'endpoint': ENDPOINT, 'query_task': 'retrieval.query', 'document_task': None,
        })
        _save_collection(data)
    return {'id': digest, 'indexed': True}


def rank(vector, top_k):
    """Return compatible images at or above the cosine cutoff, highest first."""
    query = _prepare_vector(vector)
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
        top_k = 6
    data = load_collection()
    cutoff = minimum_score()
    mismatched = 0
    compatible = 0
    scored = []
    for item in data['items']:
        if not isinstance(item, dict):
            mismatched += 1
            continue
        stored = item.get('vector')
        if not _vector_ok(stored):
            mismatched += 1
            continue
        compatible += 1
        score = sum(left * float(right) for left, right in zip(query, stored))
        if score < cutoff:
            continue
        scored.append((score, item))
    if data['items'] and compatible == 0:
        raise ValueError('dimension_mismatch')
    scored.sort(key=lambda pair: pair[0], reverse=True)
    rows = []
    for score, item in scored[:top_k]:
        rows.append({
            'id': item.get('id', ''),
            'title': item.get('title') or 'Indexed image',
            'source_name': item.get('source_name') or '',
            'source_page': item.get('source_page') or '',
            'score': round(score, 4),
        })
    return rows


def image_file(image_id):
    if not isinstance(image_id, str) or len(image_id) != 64 or any(character not in '0123456789abcdef' for character in image_id):
        raise ValueError('invalid_image')
    root = (collection_dir() / 'images').resolve()
    path = (root / (image_id + '.jpg')).resolve()
    if path.parent != root or not path.is_file():
        raise ValueError('invalid_image')
    return path
