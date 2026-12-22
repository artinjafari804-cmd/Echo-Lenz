"""Local website bridge to the user's original Echo Lenz search model."""
import base64
import hashlib
import binascii
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import tempfile
import uuid
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from models import fal_images, gemini_images
from models import pollinations_images, pollinations_vision, nearby_places, face_traits
CONFIG = Path(os.environ.get('ECHO_LENZ_ENV_FILE', str(ROOT / '.env')))
for line in CONFIG.read_text(encoding='utf-8-sig').splitlines() if CONFIG.exists() else []:
    if '=' in line and not line.lstrip().startswith('#'):
        key, value = line.split('=', 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
spec = importlib.util.spec_from_file_location('echo_lenz_model', ROOT / 'models' / 'echo_lenz_simple.py')
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)
_jina_spec = importlib.util.spec_from_file_location('jina_clip', ROOT / 'models' / 'jina_clip.py')
jina = importlib.util.module_from_spec(_jina_spec)
_jina_spec.loader.exec_module(jina)
_openclip_spec = importlib.util.spec_from_file_location('openclip_local', ROOT / 'models' / 'openclip_local.py')
openclip = importlib.util.module_from_spec(_openclip_spec)
_openclip_spec.loader.exec_module(openclip)
PORT = int(os.environ.get('API_PORT', '8767'))
RESULT_LIMIT = 6
MAX_BODY = 70 * 1024 * 1024
ORIGINS = {'null', f'http://127.0.0.1:{PORT}', f'http://localhost:{PORT}'}


_random_lock = threading.Lock()
_known_public_images = {}
_report_image_urls = set()
_report_image_lock = threading.Lock()
_stats_lock = threading.Lock()
_stats_path = ROOT / 'data' / 'site_search_stats.json'
_stats_categories = ('nature', 'fashion', 'industry', 'living', 'food', 'other')

def site_stats(category=None):
    """Small local aggregate for visitors of this server; never stores queries or images."""
    with _stats_lock:
        try:
            counts = json.loads(_stats_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            counts = {}
        counts = {name: int(counts.get(name, 0)) if isinstance(counts.get(name, 0), int) and counts.get(name, 0) >= 0 else 0
                  for name in _stats_categories}
        if category in _stats_categories:
            counts[category] += 1
            temporary = _stats_path.with_suffix('.tmp')
            temporary.write_text(json.dumps(counts), encoding='utf-8')
            temporary.replace(_stats_path)
        return {'counts': counts, 'total': sum(counts.values())}
_shown_random_hashes = set()
_last_random_hash = None
_RANDOM_GROUPS = [
    ['robotic arm in modern factory photo', 'astronaut in space suit photo',
     'retro film camera product photo', 'space rocket on launch pad photo',
     'computer microchip macro photo'],
    ['alpine lake landscape photo', 'desert dunes at sunrise photo',
     'waterfall in rainforest photo', 'northern lights landscape photo',
     'lavender field landscape photo'],
    ['vintage car on city street photo', 'sailing boat on blue sea photo',
     'classic bicycle by wall photo', 'mountain train journey photo',
     'yellow tram on city street photo'],
    ['lighthouse on rocky coast photo', 'old library interior photo',
     'modern glass architecture photo', 'suspension bridge at dusk photo',
     'colorful geometric building photo'],
    ['ceramic coffee cup still life photo', 'sushi platter food photography',
     'fresh strawberries still life photo', 'antique clock still life photo',
     'piano in sunlit room photo'],
    ['jellyfish underwater photo', 'sunflower field landscape photo',
     'coral reef underwater photography', 'forest mushroom macro photo',
     'flower bouquet studio photo'],
    ['bright street market photography', 'theatre stage with red curtains photo',
     'Japanese garden bridge photo', 'wooden cabin in forest photo',
     'golden saxophone on dark background photo'],
    ['abstract glass sculpture studio photo', 'hot air balloon over mountains photo',
     'snow covered mountain village photo', 'kayak on turquoise lake photo',
     'airplane cockpit interior photo'],
]
_RANDOM_TOPICS = [topic for group in _RANDOM_GROUPS for topic in group]
_random_topics_left = []
_last_random_topic = None


def _random_image_rows(topic):
    providers = []
    if _serpapi_key():
        providers.append(('serpapi', 'https://serpapi.com/search',
                          {'engine': 'google_images', 'q': topic, 'api_key': _serpapi_key()}))
    if model.api1:
        providers.append(('searchapi', 'https://www.searchapi.io/api/v1/search',
                          {'engine': 'google_images', 'q': topic, 'safe': 'active'}))
    providers.sort(key=lambda item: item[0] != 'searchapi')
    for provider, endpoint, params in providers:
        try:
            headers = {'Authorization': 'Bearer ' + model.api1} if provider == 'searchapi' else {}
            response = requests.get(endpoint, headers=headers, params=params, timeout=(3, 10))
            response.raise_for_status()
            data = response.json()
            if data.get('error'):
                continue
            rows = data.get('images_results' if provider == 'serpapi' else 'images', [])
            if not isinstance(rows, list) or not rows:
                continue
            if provider == 'serpapi':
                return [{'thumbnail': row.get('thumbnail', ''), 'title': row.get('title', ''),
                         'original': {'link': row.get('original', '')},
                         'source': {'name': row.get('source', ''), 'link': row.get('link', '')}}
                        for row in rows if isinstance(row, dict)]
            return rows
        except (requests.RequestException, ValueError):
            continue
    raise ValueError('random_photo_unavailable')

def random_photo():
    """Draw from forty distinct photo themes before any theme repeats."""
    global _random_topics_left, _last_random_topic, _last_random_hash
    with _random_lock:
        if not _random_topics_left:
            groups = [list(group) for group in _RANDOM_GROUPS]
            for group in groups:
                random.shuffle(group)
            order = list(range(len(groups)))
            random.shuffle(order)
            if _last_random_topic in _RANDOM_GROUPS[order[0]]:
                order[0], order[1] = order[1], order[0]
            _random_topics_left = list(reversed([groups[index].pop() for _ in range(5) for index in order]))
            _shown_random_hashes.clear()
            if _last_random_hash:
                _shown_random_hashes.add(_last_random_hash)
        for _ in range(min(2, len(_random_topics_left))):
            topic = _random_topics_left.pop()
            try:
                rows = _random_image_rows(topic)
            except ValueError:
                _random_topics_left.insert(0, topic)
                continue
            random.shuffle(rows)
            for row in rows[:12]:
                thumbnail = row.get('thumbnail', '')
                host = urlsplit(thumbnail).hostname if isinstance(thumbnail, str) else None
                if host not in {'encrypted-tbn0.gstatic.com','encrypted-tbn1.gstatic.com','encrypted-tbn2.gstatic.com','encrypted-tbn3.gstatic.com'}:
                    continue
                try:
                    preview = requests.get(thumbnail, timeout=(5, 8), allow_redirects=False)
                    preview.raise_for_status()
                    image = preview.content
                    if not image.startswith(b'\xff\xd8\xff') or len(image) > 4 * 1024 * 1024:
                        continue
                except requests.RequestException:
                    continue
                image_hash = hashlib.sha256(image).hexdigest()
                if image_hash in _shown_random_hashes:
                    continue
                related = [dict(r, image=r.get('original') or {}, link=(r.get('source') or {}).get('link', ''), source=(r.get('source') or {}).get('name', '')) for r in rows if r is not row and isinstance(r.get('source'), dict)][:30]
                _known_public_images[image_hash] = {'url': thumbnail, 'related': related}
                if len(_known_public_images) > 256:
                    _known_public_images.pop(next(iter(_known_public_images)))
                _last_random_topic = topic
                _last_random_hash = image_hash
                _shown_random_hashes.add(image_hash)
                source = row.get('source') or {}
                return {'image': 'data:image/jpeg;base64,' + base64.b64encode(image).decode(),
                        'id': thumbnail, 'title': str(row.get('title') or 'Discovery'),
                        'source': source.get('name', '') if isinstance(source, dict) else str(source),
                        'source_url': model.image_source(source.get('link')) if isinstance(source, dict) else ''}
            _random_topics_left.insert(0, topic)
        raise ValueError('random_photo_unavailable')


def _serpapi_key():
    return os.environ.get('SERPAPI_API_KEY', '').strip()


def _normalize_serpapi_matches(matches):
    rows = []
    for item in matches:
        if not isinstance(item, dict):
            continue
        image = item.get('image')
        if isinstance(image, str):
            image = {'link': image}
        elif not isinstance(image, dict):
            image = {}
        source = item.get('source')
        if not isinstance(source, str):
            source = ''
        rows.append({'title': item.get('title') or '', 'source': source,
                     'link': item.get('link') or '', 'thumbnail': item.get('thumbnail') or '',
                     'image': image, 'address': item.get('address') or '',
                     'latitude': item.get('latitude'), 'longitude': item.get('longitude')})
    return rows


def serpapi_visual_matches(image_url, timeout=(10, 60)):
    """Google Lens visual matches from SerpApi. Does not call SearchAPI."""
    key = _serpapi_key()
    if not key:
        raise ValueError('missing_credentials')
    if not model.image_source(image_url) or image_url.startswith('data:'):
        raise ValueError('invalid_image_url')
    response = requests.get(
        'https://serpapi.com/search',
        params={'engine': 'google_lens', 'type': 'visual_matches', 'url': image_url, 'api_key': key},
        timeout=timeout, allow_redirects=False)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError('SerpApi returned an invalid response.')
    if data.get('error'):
        raise ValueError('Search failed. Check your SerpApi key and quota.')
    matches = data.get('visual_matches', [])
    if not isinstance(matches, list):
        raise ValueError('SerpApi returned an invalid results list.')
    return _normalize_serpapi_matches(matches)


def visual_matches_with_fallback(image_url, selected):
    """Try the chosen search service, then the other using the same image URL."""
    providers = (selected, 'searchapi' if selected == 'serpapi' else 'serpapi')
    last_error = None
    for provider in providers:
        if provider == 'serpapi' and not _serpapi_key():
            continue
        if provider == 'searchapi' and not model.api1:
            continue
        try:
            matches = (serpapi_visual_matches(image_url, timeout=(6, 22)) if provider == 'serpapi'
                       else model.search_matches_url(image_url, timeout=(6, 22)))
            if matches:
                return matches, provider
            last_error = ValueError('no_visual_matches')
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            print(f'{provider} search unavailable; trying the next provider.', flush=True)
    if last_error:
        raise last_error
    raise ValueError('missing_credentials')


_GSTATIC_HOSTS = {
    'encrypted-tbn0.gstatic.com', 'encrypted-tbn1.gstatic.com',
    'encrypted-tbn2.gstatic.com', 'encrypted-tbn3.gstatic.com',
}
_JINA_ERRORS = {
    'missing_jina_key', 'invalid_embedding', 'dimension_mismatch', 'jina_unauthorized',
    'jina_quota', 'jina_unavailable', 'jina_invalid_request', 'invalid_collection', 'invalid_image',
}


def google_image_request(provider, query):
    """Same Google Images parameters already used for random photographs."""
    if provider == 'serpapi':
        return ('https://serpapi.com/search',
                {'engine': 'google_images', 'q': query, 'api_key': _serpapi_key()}, {})
    return ('https://www.searchapi.io/api/v1/search',
            {'engine': 'google_images', 'q': query, 'safe': 'active'},
            {'Authorization': 'Bearer ' + model.api1.strip()})


def _matches_from_google_rows(rows, provider):
    matches = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if provider == 'serpapi':
            original = row.get('original')
            image = {'link': original} if isinstance(original, str) else {}
            source_name = row.get('source') if isinstance(row.get('source'), str) else ''
            source_link = row.get('link') if isinstance(row.get('link'), str) else ''
        else:
            original = row.get('original') if isinstance(row.get('original'), dict) else {}
            image = original if isinstance(original.get('link'), str) else {}
            source = row.get('source') if isinstance(row.get('source'), dict) else {}
            source_name = str(source.get('name') or '')
            source_link = source.get('link') if isinstance(source.get('link'), str) else ''
        thumbnail = row.get('thumbnail') if isinstance(row.get('thumbnail'), str) else ''
        matches.append({'title': str(row.get('title') or ''), 'source': source_name,
                        'link': source_link, 'thumbnail': thumbnail, 'image': image,
                        'address': row.get('address') or '',
                        'latitude': row.get('latitude'), 'longitude': row.get('longitude')})
    return matches


def fetch_google_images(query, provider):
    if provider == 'serpapi' and not _serpapi_key():
        raise ValueError('missing_credentials')
    if provider == 'searchapi' and not str(model.api1).strip():
        raise ValueError('missing_credentials')
    endpoint, params, headers = google_image_request(provider, query)
    response = requests.get(endpoint, headers=headers, params=params, timeout=(8, 40), allow_redirects=False)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or data.get('error'):
        raise ValueError('provider_error')
    rows = data.get('images_results' if provider == 'serpapi' else 'images', [])
    if not isinstance(rows, list):
        raise ValueError('provider_error')
    return _matches_from_google_rows(rows, provider)


def google_images_with_fallback(query, selected):
    """Try the chosen provider, then the other, using the text query itself."""
    providers = (selected, 'searchapi' if selected == 'serpapi' else 'serpapi')
    last_error = None
    for provider in providers:
        if provider == 'serpapi' and not _serpapi_key():
            continue
        if provider == 'searchapi' and not str(model.api1).strip():
            continue
        try:
            matches = fetch_google_images(query, provider)
            if matches:
                return matches, provider
            last_error = ValueError('no_image_results')
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            print(f'{provider} image search unavailable; trying the next provider.', flush=True)
    if last_error:
        raise last_error
    raise ValueError('missing_credentials')


def download_gstatic_jpeg(url):
    host = urlsplit(url).hostname if isinstance(url, str) else None
    if host not in _GSTATIC_HOSTS:
        raise ValueError('invalid_image')
    response = requests.get(url, timeout=(5, 12), allow_redirects=False)
    response.raise_for_status()
    image = response.content
    if not image.startswith(b'\xff\xd8\xff') or len(image) > 4 * 1024 * 1024:
        raise ValueError('invalid_image')
    return image


def public_result_rows(matches, limit):
    candidates = model.collect_photos(matches)
    rows = []
    for urls in candidates[:limit]:
        match = next((row for row in matches if isinstance(row, dict) and
                      (row.get('thumbnail') in urls or
                       (isinstance(row.get('image'), dict) and row['image'].get('link') in urls))), {})
        rows.append({'title': str(match.get('title') or ''),
                     'source_name': str(match.get('source') or ''),
                     'source_page': model.image_source(match.get('link')) or '',
                     'store_address': str(match.get('address') or ''),
                     'store_latitude': match.get('latitude') if isinstance(match.get('latitude'), (int, float)) else None,
                     'store_longitude': match.get('longitude') if isinstance(match.get('longitude'), (int, float)) else None,
                     'thumbnail_url': urls[0], 'media_url': urls[-1], 'image_candidates': urls})
    with _report_image_lock:
        for row in rows:
            _report_image_urls.update(url for url in row['image_candidates'] if isinstance(url, str) and url.startswith('https://'))
        if len(_report_image_urls) > 500:
            _report_image_urls.clear()
    return rows


def _internal_text_results(query, top_k):
    try:
        status = jina.collection_status()
        if status['items'] == 0:
            return [], 'empty_collection', None
        if status['compatible'] == 0:
            return [], 'error', 'dimension_mismatch'
        rows = jina.rank(jina.embed_text(query), top_k)
        if not rows:
            return [], 'no_relevant_matches', None
        results = []
        for item in rows:
            url = '/jina-image/' + item['id']
            results.append({'id': item['id'], 'title': item['title'], 'source_name': item['source_name'],
                            'source_page': item['source_page'], 'thumbnail_url': url, 'media_url': url,
                            'score': item['score']})
        return results, 'ok', None
    except ValueError as exc:
        code = str(exc)
        return [], 'error', code if code in _JINA_ERRORS else 'jina_unavailable'
    except requests.Timeout:
        return [], 'error', 'jina_unavailable'
    except requests.RequestException:
        return [], 'error', 'jina_unavailable'


def _internet_text_results(query, provider, top_k):
    try:
        matches, used = google_images_with_fallback(query, provider)
        rows = public_result_rows(matches, top_k)
        if not rows:
            return [], used, 'no_image_results'
        return rows, used, None
    except ValueError as exc:
        code = str(exc)
        if code not in {'missing_credentials', 'no_image_results', 'provider_error'}:
            code = 'provider_error'
        return [], provider, code
    except requests.Timeout:
        return [], provider, 'provider_timeout'
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else 0
        if status == 429:
            return [], provider, 'provider_quota'
        if status in (401, 403):
            return [], provider, 'provider_unauthorized'
        return [], provider, 'provider_error'
    except requests.RequestException:
        return [], provider, 'provider_connection_failed'


def text_search(payload):
    """Embed a description with jina-clip-v2 and query Google Images with the same text."""
    if not isinstance(payload, dict):
        raise ValueError('invalid_request')
    query = payload.get('query')
    if not isinstance(query, str):
        raise ValueError('empty_query')
    query = ' '.join(query.split())
    if not query:
        raise ValueError('empty_query')
    if len(query) > 500:
        raise ValueError('query_too_long')
    provider = payload.get('provider', 'serpapi')
    if provider not in ('serpapi', 'searchapi'):
        raise ValueError('invalid_provider')
    top_k = payload.get('top_k', RESULT_LIMIT)
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= RESULT_LIMIT:
        top_k = RESULT_LIMIT
    internal, internal_status, internal_error = _internal_text_results(query, top_k)
    internet, used, internet_error = _internet_text_results(query, provider, top_k)
    try:
        indexed = jina.collection_status()['compatible']
    except ValueError:
        indexed = 0
    return {'query': query, 'provider': used or provider, 'model': jina.MODEL, 'collection': jina.COLLECTION,
            'dimensions': jina.DIMENSIONS, 'indexed': indexed, 'internal': internal, 'internet': internet,
            'internal_status': internal_status, 'internal_error': internal_error, 'internet_error': internet_error}


def internet_text_search(payload):
    """Google Images text search only. Does not embed the query."""
    if not isinstance(payload, dict):
        raise ValueError('invalid_request')
    query = payload.get('query')
    if not isinstance(query, str):
        raise ValueError('empty_query')
    query = ' '.join(query.split())
    if not query:
        raise ValueError('empty_query')
    if len(query) > 500:
        raise ValueError('query_too_long')
    provider = payload.get('provider', 'serpapi')
    if provider not in ('serpapi', 'searchapi'):
        raise ValueError('invalid_provider')
    top_k = payload.get('top_k', RESULT_LIMIT)
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= RESULT_LIMIT:
        top_k = RESULT_LIMIT
    features = payload.get('face_features')
    if features is not None:
        features = face_traits.validate(features)
    if features:
        queries = face_traits.search_queries(features)
        with ThreadPoolExecutor(max_workers=2) as pool:
            searches = list(pool.map(lambda q: _internet_text_results(q, provider, 18), queries))
        rows, seen = [], set()
        used, error = provider, None
        for candidates, actual, failure in searches:
            if failure:
                error = failure
                continue
            used = actual
            for row in candidates:
                identity = row.get('media_url') or row.get('thumbnail_url')
                if identity and identity not in seen:
                    seen.add(identity)
                    rows.append(row)
        # Interleave the two queries so verification covers both retrieval paths.
        rows.sort(key=lambda row: min((group.index(row) for group, _, _ in searches if row in group), default=99))
        if rows:
            error = None
    else:
        rows, used, error = _internet_text_results(query, provider, top_k)
    verification = None
    if features and not error:
        visual = _visual_module()
        try:
            rows, verification = face_traits.filter_rows(rows, features, lambda urls: visual.download_first_available(urls, visual.download_public_image))
            verification['query_variants'] = len(queries)
        except ValueError as exc:
            rows, error = [], 'face_filter_credit' if str(exc) == 'face_filter_credit' else 'face_filter_unavailable'
    return {'source': 'internet', 'mode': 'text', 'query': query, 'provider': used or provider,
            'count': len(rows), 'results': rows[:top_k], 'error': error, 'face_filter': verification}


def _decode_data_image(data):
    if not isinstance(data, str) or ',' not in data:
        raise openclip.LocalSearchError('invalid_image', 'The image could not be read.')
    prefix, encoded = data.split(',', 1)
    if prefix not in {'data:image/png;base64', 'data:image/jpeg;base64', 'data:image/webp;base64',
                      'data:image/gif;base64', 'data:image/bmp;base64'}:
        raise openclip.LocalSearchError('invalid_image', 'The image could not be read.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except binascii.Error as exc:
        raise openclip.LocalSearchError('invalid_image', 'The image could not be read.') from exc
    if not 0 < len(raw) <= 15 * 1024 * 1024:
        raise openclip.LocalSearchError('file_too_large', 'The image is larger than 15 MB.')
    return raw


def compose_image(payload):
    """Edit supplied images from the instruction; never pass off a cutout as try-on."""
    images = payload.get('images')
    prompt = payload.get('prompt')
    if not isinstance(images, list) or not 2 <= len(images) <= 4 or not isinstance(prompt, str) or not 3 <= len(prompt.strip()) <= 500:
        raise ValueError('invalid_compose_request')
    raw_images = [_decode_data_image(image) for image in images]
    request_text = prompt.strip()
    try_on = bool(re.search(r'\b(wear|wearing|worn|dress|outfit|try.?on|put on)\b|بپوش|لباس|پوشیده|يرتدي|ارتد|يرتدي|porter|vêtir|vestir|tragen|穿上|穿着|पहन', request_text, re.I))
    compose_provider = os.environ.get('COMPOSE_PROVIDER', os.environ.get('IMAGE_PROVIDER', 'pollinations')).strip().lower()
    if compose_provider not in {'pollinations', 'gemini'}:
        raise ValueError('compose_provider_invalid')
    if compose_provider == 'pollinations' and not os.environ.get('POLLINATIONS_API_KEY', '').strip():
        raise ValueError('pollinations_key_missing')
    instruction = (
        'Perform a realistic virtual clothing try-on using the reference photos. '
        'Use the person or child in the person photo as the subject. Dress that same person in the exact clothing item shown in the garment photo. '
        'Fit the garment to their actual pose and body, with natural fabric folds, shadows, perspective and occlusion. '
        'Keep their face, age, hair, identity, body proportions and surroundings consistent. '
        'Do not make a mannequin, a side-by-side collage, or place a flat garment over the photograph. '
        'Follow the user instruction: ' + request_text + '. Return only the edited finished photograph.'
        if try_on else
        'Create one coherent photorealistic image using all reference images. '
        'Follow the spatial relationship in this instruction exactly: ' + request_text +
        '. Preserve the recognizable objects from the references. Return the finished image.'
    )
    if compose_provider == 'gemini':
        result = gemini_images.generate(instruction, images)
    else:
        composition_model = os.environ.get('POLLINATIONS_COMPOSE_MODEL', 'microsoft/mai-image-2.7-flash').strip()
        result = pollinations_images.generate(instruction, images, model=composition_model)
    result['intent'] = 'try_on' if try_on else 'scene'
    return result


_FACE_OPTIONS = {
    'gender': {'woman', 'man'}, 'face': {'oval', 'round', 'square'},
    'skin': {'#f3c4a4', '#d99c79', '#a96645', '#684337'},
    'eyes': {'almond', 'round', 'narrow'}, 'brows': {'soft', 'arched', 'bold'},
    'nose': {'small', 'straight', 'wide'}, 'mouth': {'soft', 'full', 'smile'},
    'hair': {'short', 'medium', 'long', 'curly'},
    'hairColor': {'#211b29', '#5b342b', '#a66b37', '#d5b470', '#656671'},
}


def face_portrait(payload):
    """Apply selected facial traits to a photograph; retain the photo reference."""
    features = face_traits.validate(payload.get('features'))
    prompt = (
        'Edit the supplied photographic portrait. Return one updated photograph of the same adult person. '
        'Apply ALL explicitly selected appearance changes below directly to this photo. '
        'Keep unrequested identity details, pose, framing, clothing and background unchanged. '
        'Do not return an illustration, avatar, unchanged source, collage or side-by-side comparison. '
        'For curly hair replace the visible hair strands with repeated natural ringlets, not merely a color tint. '
        'Hair length, texture and color are independent controls. Apply iris pigment only inside the irises; '
        'preserve pupils, sclera and natural reflections. Preserve realistic pores, individual eyebrow hairs, '
        'normal facial asymmetry and anatomical eye, nose and lip boundaries. '
        'Apply expression changes consistently to cheeks, eyelids and mouth. '
        'Requested visual changes take priority where they conflict with the original photo. '
        'Never infer nationality or ethnicity. Use neutral photographic lighting so the selected colors remain visible. '
        'Before returning, check every selected trait against the request. Return only the edited photograph.\n'
        + face_traits.trait_descriptions(features)
    )
    if payload.get('image'):
        _decode_data_image(payload['image'])
        reference = payload['image']
    else:
        filename = 'portrait-woman-hd.jpg' if features['gender'] == 'woman' else 'portrait-man-hd.jpg'
        reference = 'data:image/jpeg;base64,' + base64.b64encode((ROOT / 'site/assets' / filename).read_bytes()).decode('ascii')
    provider = os.environ.get('FACE_PROVIDER', os.environ.get('IMAGE_PROVIDER', 'pollinations')).strip().lower()
    if provider == 'gemini':
        return gemini_images.generate(prompt, [reference])
    if provider != 'pollinations':
        raise ValueError('face_provider_invalid')
    if os.environ.get('POLLINATIONS_API_KEY', '').strip():
        return pollinations_images.generate(prompt, [reference], model=os.environ.get('POLLINATIONS_FACE_MODEL', 'microsoft/mai-image-2.7-flash'))
    return fal_images.generate('fal-ai/flux-2-pro/edit', prompt, [reference])


def local_search(payload):
    """Search the local OpenCLIP index. Does not upload the query or call a provider."""
    if not isinstance(payload, dict):
        raise openclip.LocalSearchError('invalid_request', 'The local search request was not valid.')
    mode = payload.get('mode', 'text')
    if mode == 'full':
        mode = 'image'
    if mode not in ('text', 'image', 'region'):
        raise openclip.LocalSearchError('invalid_mode', 'Search mode must be text, image, or region.')
    top_k = openclip.clamp_top_k(payload.get('top_k', openclip.DEFAULT_TOP_K))
    if mode == 'text':
        return openclip.search_text(payload.get('query'), top_k)
    return openclip.search_image(_decode_data_image(payload.get('image', '')), top_k, mode)


_EXPERIMENTAL_SEARCH = None


def _experimental_module():
    """Load the isolated selector once. The cache is the module, not a query or image."""
    global _EXPERIMENTAL_SEARCH
    if _EXPERIMENTAL_SEARCH is None:
        path = ROOT / 'models' / 'runtime' / 'retrieval-diagnostics' / 'controlled-integration' / 'experimental_search.py'
        spec = importlib.util.spec_from_file_location('experimental_local_search', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _EXPERIMENTAL_SEARCH = module
    return _EXPERIMENTAL_SEARCH


_VISUAL_SIMILARITY = None
_VISUAL_MTIME = None


def _visual_module():
    """Load the isolated visual analysis. A changed source file replaces the cached copy."""
    global _VISUAL_SIMILARITY, _VISUAL_MTIME
    path = ROOT / 'models' / 'runtime' / 'visual-similarity-analysis' / 'visual_similarity.py'
    mtime = path.stat().st_mtime
    if _VISUAL_SIMILARITY is None or mtime != _VISUAL_MTIME:
        spec = importlib.util.spec_from_file_location('visual_similarity_experimental', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _VISUAL_SIMILARITY = module
        _VISUAL_MTIME = mtime
    return _VISUAL_SIMILARITY


def _dataset_bytes(image_id):
    try:
        return openclip.image_path(image_id).read_bytes()
    except openclip.LocalSearchError:
        return None


def experimental_visual_similarity(payload):
    """Color comparison for image results. It does not rank or replace a search."""
    def appearance(left, right):
        keys = [hashlib.sha256(raw).hexdigest() for raw in (left, right)]
        if keys[0] == keys[1]:
            return 1.0
        with _SEMANTIC_CACHE_LOCK:
            cached = [_SEMANTIC_EMBEDDINGS.get(key) for key in keys]
        missing = [i for i, value in enumerate(cached) if value is None]
        if missing:
            raw_images = (left, right)
            vectors = openclip.encode_images([openclip._open_rgb(raw_images[i]) for i in missing])
            with _SEMANTIC_CACHE_LOCK:
                for index, vector in zip(missing, vectors):
                    cached[index] = vector
                    if len(_SEMANTIC_EMBEDDINGS) >= 128:
                        _SEMANTIC_EMBEDDINGS.pop(next(iter(_SEMANTIC_EMBEDDINGS)))
                    _SEMANTIC_EMBEDDINGS[keys[index]] = vector
        return float(cached[0] @ cached[1])
    visual = _visual_module()
    foreground = lambda left, right: visual._segmentation_module().compare_foreground(left, right, appearance)
    return visual.handle(payload, _decode_data_image, _dataset_bytes, foreground=foreground)


_SEMANTIC_EMBEDDINGS = {}
_SEMANTIC_CACHE_LOCK = threading.Lock()


def semantic_similarity(payload):
    """Compare actual images using compatible CLIP vectors and bounded batches."""
    query = payload.get('query')
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 500:
        raise ValueError('invalid_query')
    targets = payload.get('targets')
    if not isinstance(targets, list) or len(targets) > 12:
        raise ValueError('invalid_targets')
    visual = _visual_module()
    clean_query = re.sub(r'\s-\S+', '', query).strip()
    vector = openclip._embed_text(clean_query)
    if payload.get('image'):
        import numpy as np
        portrait = openclip._open_rgb(_decode_data_image(payload['image']))
        appearance = openclip.encode_image(portrait)
        vector = .35 * vector + .65 * appearance
        vector = vector / max(float(np.linalg.norm(vector)), 1e-12)

    def prepare(item):
        if not isinstance(item, dict) or not isinstance(item.get('key'), str):
            return None
        key = item['key']
        try:
            if item.get('source') == 'internal':
                return {'key': key, 'vector': openclip.indexed_vector(item.get('image_id'))}
            urls = item.get('image_urls') or [item.get('image_url')]
            raw = visual.download_first_available(urls[:3], visual.download_public_image)
            digest = hashlib.sha256(raw).hexdigest()
            with _SEMANTIC_CACHE_LOCK:
                cached = _SEMANTIC_EMBEDDINGS.get(digest)
            if cached is not None:
                return {'key': key, 'vector': cached}
            return {'key': key, 'digest': digest, 'image': openclip._open_rgb(raw)}
        except Exception:
            return {'key': key, 'error': 'image_unavailable'}

    with ThreadPoolExecutor(max_workers=4) as pool:
        prepared = [entry for entry in pool.map(prepare, targets) if entry]
    uncached = [entry for entry in prepared if 'image' in entry]
    for start in range(0, len(uncached), 4):
        batch = uncached[start:start + 4]
        vectors = openclip.encode_images([entry['image'] for entry in batch])
        with _SEMANTIC_CACHE_LOCK:
            for entry, embedding in zip(batch, vectors):
                entry['vector'] = embedding
                if len(_SEMANTIC_EMBEDDINGS) >= 128:
                    _SEMANTIC_EMBEDDINGS.pop(next(iter(_SEMANTIC_EMBEDDINGS)))
                _SEMANTIC_EMBEDDINGS[entry['digest']] = embedding
    rows = []
    for entry in prepared:
        embedding = entry.get('vector')
        score = None if embedding is None else round(max(0.0, min(1.0, float(embedding @ vector))) * 100, 1)
        rows.append({'key': entry['key'], 'overall': score, 'metric': 'semantic',
                     'overall_reason': 'image_unavailable' if score is None else None})
    return {'results': rows}


def experimental_local_search(payload):
    """Isolated Arm E search. Text search stays on the production text ranker.

    The response uses the same fields as /local-search. Studio calls this route.
    /local-search, /search, and /internet-search are unchanged.
    """
    if not isinstance(payload, dict):
        raise openclip.LocalSearchError('invalid_request', 'The local search request was not valid.')
    mode = payload.get('mode', 'text')
    if mode == 'full':
        mode = 'image'
    if mode not in ('text', 'image', 'region', 'blend'):
        raise openclip.LocalSearchError('invalid_mode', 'Search mode must be text, image, region, or blend.')
    top_k = openclip.clamp_top_k(payload.get('top_k', openclip.DEFAULT_TOP_K))
    if mode == 'text':
        return openclip.search_text(payload.get('query'), top_k)
    if mode == 'blend':
        images = payload.get('images')
        if not isinstance(images, list) or not 2 <= len(images) <= 4:
            raise openclip.LocalSearchError('invalid_image', 'Select two to four images.')
        raw_images = [_decode_data_image(image) for image in images]
        return openclip.search_blend(raw_images, payload.get('prompt', ''), top_k)
    raw = _decode_data_image(payload.get('image', ''))
    response = _experimental_module().search_image(openclip, raw, top_k, mode)
    if len(response.get('results', [])) < top_k:
        baseline = openclip.search_image(raw, top_k, mode)
        seen = {item.get('image_id') for item in response.get('results', [])}
        for item in baseline.get('results', []):
            if item.get('image_id') not in seen:
                response['results'].append(item)
                seen.add(item.get('image_id'))
                if len(response['results']) >= top_k:
                    break
        response['count'] = len(response['results'])
        response['match_status'] = 'success' if response['results'] else 'no_match'
    if len(response.get('results',[]))>1:
        try:
            import sys
            if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
            from models.local_dino import rerank
            response['results']=rerank(raw,response['results'])
            response['reranker']='dinov2-small'
        except (ImportError,ValueError,RuntimeError,OSError) as error:
            response['reranker']='clip_fallback'
            print('Local appearance reranker unavailable:',type(error).__name__,flush=True)
    return response


_UPLOAD_RETRY_AT = 0.0
_DESCRIPTION_SEARCH_CACHE = {}
_DESCRIPTION_SEARCH_LOCK = threading.Lock()

def description_search(image, provider):
    """Grounded fallback for unavailable upload/Lens services; never label it reverse search."""
    digest = hashlib.sha256(image).hexdigest()
    with _DESCRIPTION_SEARCH_LOCK:
        cached = _DESCRIPTION_SEARCH_CACHE.get(digest)
    if cached:
        query = cached
    else:
        observed = pollinations_vision.analyze(image)
        subject = str(observed.get('subject') or '').strip()
        caption_text = str(observed.get('captions', {}).get('en') or '').strip()
        query = ' '.join((subject + ' ' + caption_text).split())[:240]
        if not query:
            raise ValueError('image_description_unavailable')
        with _DESCRIPTION_SEARCH_LOCK:
            if len(_DESCRIPTION_SEARCH_CACHE) >= 64:
                _DESCRIPTION_SEARCH_CACHE.pop(next(iter(_DESCRIPTION_SEARCH_CACHE)))
            _DESCRIPTION_SEARCH_CACHE[digest] = query
    matches, used = google_images_with_fallback(query, provider)
    return matches, used

def search(payload):
    global _UPLOAD_RETRY_AT
    if payload.get('consent') is not True:
        raise ValueError('consent_required')
    mode = payload.get('mode', 'full')
    if mode not in ('full', 'region'):
        raise ValueError('invalid_mode')
    provider = payload.get('provider', 'searchapi')
    if provider not in ('serpapi', 'searchapi'):
        raise ValueError('invalid_provider')
    if not (model.api1 or _serpapi_key()):
        raise ValueError('missing_credentials')
    data = payload.get('image', '')
    if not isinstance(data, str) or ',' not in data:
        raise ValueError('invalid_image')
    prefix, encoded = data.split(',', 1)
    suffixes = {'data:image/png;base64': '.png', 'data:image/jpeg;base64': '.jpg',
                'data:image/webp;base64': '.webp', 'data:image/gif;base64': '.gif',
                'data:image/bmp;base64': '.bmp'}
    if prefix not in suffixes:
        raise ValueError('invalid_image')
    try:
        image = base64.b64decode(encoded, validate=True)
    except binascii.Error:
        raise ValueError('invalid_image') from None
    if not 0 < len(image) <= 15 * 1024 * 1024:
        raise ValueError('file_too_large')
    public_reference = _known_public_images.get(hashlib.sha256(image).hexdigest()) if mode == 'full' else None
    method = 'visual_matches'
    try:
        if public_reference:
            matches, provider = visual_matches_with_fallback(public_reference['url'], provider)
        else:
            if time.monotonic() < _UPLOAD_RETRY_AT:
                raise RuntimeError('upload_temporarily_unavailable')
            with tempfile.TemporaryDirectory(prefix='echo-lenz-query-') as directory:
                path = Path(directory) / ('query' + suffixes[prefix])
                path.write_bytes(image)
                try:
                    uploaded = model.upload_image(path, timeout=(4, 8))
                except (RuntimeError, requests.RequestException):
                    _UPLOAD_RETRY_AT = time.monotonic() + 120
                    raise
                try:
                    matches, provider = visual_matches_with_fallback(uploaded, provider)
                finally:
                    model.delete_uploaded_image(uploaded)
    except (requests.RequestException, ValueError, RuntimeError):
        if public_reference and public_reference.get('related'):
            matches = public_reference['related']
        else:
            matches, provider = description_search(image, provider)
        method = 'related_topic'
    # Use the reference script's thumbnail/original fallback order and deduplication.
    candidates = model.collect_photos(matches)
    rows = []
    for urls in candidates[:40]:
        match = next((r for r in matches if isinstance(r, dict) and
                      (r.get('thumbnail') in urls or
                       (isinstance(r.get('image'), dict) and r['image'].get('link') in urls))), {})
        rows.append({'title': str(match.get('title') or ''),
                     'source_name': str(match.get('source') or ''),
                     'source_page': model.image_source(match.get('link')) or '',
                     'thumbnail_url': urls[0], 'media_url': urls[-1], 'image_candidates': urls})
    with _report_image_lock:
        for row in rows:
            _report_image_urls.update(url for url in row['image_candidates'] if url.startswith('https://'))
        if len(_report_image_urls) > 500:
            _report_image_urls.clear()
    return {'results': rows, 'mode': mode, 'provider': provider,
            'model': 'serpapi' if provider == 'serpapi' else 'echo_lenz_simple.py',
            'search_method': method, 'image_forwarded': not bool(public_reference)}


_caption_slots = threading.Semaphore(2)
_CAPTION_LIMIT = 7 * 1024 * 1024
_CAPTION_FULL = (
    'Look only at this image. Write one caption of 8 to 15 words describing the main subject '
    'and the most important visible details. Use natural English. Do not guess beyond what is visible. '
    'Return only the caption.'
)
_CAPTION_REGION = (
    'Look only at this selected image region. Write one caption of 8 to 15 words describing the visible '
    'subject and its most important visible details. Do not describe anything outside this region. '
    'Use natural English. Return only the caption.'
)


def _caption_key():
    return os.environ.get('GEMINI_CAPTION_API_KEY', '').strip()


def _openrouter_key():
    return os.environ.get('OPENROUTER_API_KEY', '').strip()


def _cloudflare_account():
    account = os.environ.get('CLOUDFLARE_ACCOUNT_ID', '').strip()
    if account and not all(character.isalnum() or character in '_-' for character in account):
        return ''
    return account


def _cloudflare_token():
    return os.environ.get('CLOUDFLARE_API_TOKEN', '').strip()


_OPENROUTER_MODEL = 'nvidia/nemotron-3.5-super-vl:free'
_CLOUDFLARE_MODEL = '@cf/moondream/moondream3.1-9B-A2B'


def _sniff_mime(raw):
    if raw.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if raw.startswith((b'GIF87a', b'GIF89a')):
        return 'image/gif'
    if raw.startswith(b'RIFF') and raw[8:12] == b'WEBP':
        return 'image/webp'
    raise ValueError('invalid_image')


def _blocked_image_host(host):
    host = (host or '').lower().rstrip('.')
    if not host or host == 'localhost' or host.endswith('.localhost') or host.endswith('.local'):
        return True
    if host in {'metadata.google.internal', 'metadata.google.internal.'}:
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_private or address.is_loopback or address.is_link_local or address.is_reserved or address.is_multicast


def _image_from_data_url(data):
    if not isinstance(data, str) or ',' not in data:
        raise ValueError('invalid_image')
    prefix, encoded = data.split(',', 1)
    if prefix not in {'data:image/png;base64', 'data:image/jpeg;base64', 'data:image/webp;base64', 'data:image/gif;base64'}:
        raise ValueError('invalid_image')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except binascii.Error:
        raise ValueError('invalid_image') from None
    if not 0 < len(raw) <= _CAPTION_LIMIT:
        raise ValueError('file_too_large')
    return raw, _sniff_mime(raw)


def _image_from_url(url):
    if not isinstance(url, str) or not url.startswith('https://') or not model.image_source(url):
        raise ValueError('invalid_image')
    if _blocked_image_host(urlsplit(url).hostname):
        raise ValueError('invalid_image')
    response = requests.get(url, timeout=(6, 20), allow_redirects=False, stream=True)
    if 300 <= response.status_code < 400:
        raise ValueError('invalid_image')
    response.raise_for_status()
    if _blocked_image_host(urlsplit(response.url).hostname):
        raise ValueError('invalid_image')
    chunks, total = [], 0
    for chunk in response.iter_content(65536):
        if not chunk:
            continue
        total += len(chunk)
        if total > _CAPTION_LIMIT:
            raise ValueError('file_too_large')
        chunks.append(chunk)
    raw = b''.join(chunks)
    if not raw:
        raise ValueError('invalid_image')
    return raw, _sniff_mime(raw)


def report_image(url):
    if not isinstance(url, str) or len(url) > 4000:
        raise ValueError('invalid_image')
    with _report_image_lock:
        if url not in _report_image_urls:
            raise ValueError('image_not_in_results')
    return _image_from_url(url)


def _clip_caption(text):
    text = ' '.join(str(text or '').split())
    if len(text) > 180:
        text = text[:180].rsplit(' ', 1)[0]
    if not text:
        raise ValueError('empty_caption')
    return text


_CAPTION_LANGUAGES = {
    'en': 'English', 'ar': 'Arabic', 'fr': 'French', 'hi': 'Hindi',
    'zh': 'Simplified Chinese', 'es': 'Spanish', 'de': 'German',
}

_CAPTION_WORDS = {
    'en': ('An image showing {object}, with {colors} tones.', 'An image with {colors} tones.', ' and '),
    'ar': ('صورة تُظهر {object} بألوان {colors}.', 'صورة بألوان {colors}.', ' و'),
    'fr': ('Une image montrant {object}, dans des tons {colors}.', 'Une image aux tons {colors}.', ' et '),
    'hi': ('{colors} रंगों वाली {object} की छवि।', '{colors} रंगों वाली छवि।', ' और '),
    'zh': ('一张显示{object}的图片，带有{colors}色调。', '一张带有{colors}色调的图片。', '和'),
    'es': ('Una imagen de {object}, con tonos {colors}.', 'Una imagen con tonos {colors}.', ' y '),
    'de': ('Ein Bild mit {object} in {colors} Farbtönen.', 'Ein Bild in {colors} Farbtönen.', ' und '),
}
_COLOR_NAMES = {
    'en': ('red','orange','yellow','green','blue','purple','pink','brown','black','white','gray'),
    'ar': ('أحمر','برتقالي','أصفر','أخضر','أزرق','بنفسجي','وردي','بني','أسود','أبيض','رمادي'),
    'fr': ('rouges','orangés','jaunes','verts','bleus','violets','roses','bruns','noirs','blancs','gris'),
    'hi': ('लाल','नारंगी','पीले','हरे','नीले','बैंगनी','गुलाबी','भूरे','काले','सफेद','स्लेटी'),
    'zh': ('红','橙','黄','绿','蓝','紫','粉','棕','黑','白','灰'),
    'es': ('rojos','naranjas','amarillos','verdes','azules','morados','rosas','marrones','negros','blancos','grises'),
    'de': ('roten','orangenen','gelben','grünen','blauen','violetten','rosa','braunen','schwarzen','weißen','grauen'),
}
_OBJECT_GROUPS = {
    'person': {'person'},
    'animal': {'bird','cat','dog','horse','sheep','cow','elephant','bear','zebra','giraffe'},
    'vehicle': {'bicycle','car','motorcycle','airplane','bus','train','truck','boat'},
    'food': {'banana','apple','sandwich','orange','broccoli','carrot','hot dog','pizza','donut','cake'},
    'device': {'tv','laptop','mouse','remote','keyboard','cell phone','microwave','oven','toaster'},
    'furniture': {'bench','chair','couch','bed','dining table','toilet'},
    'plant': {'potted plant'},
}
_OBJECT_WORDS = {
    'en': ('a person','an animal','a vehicle','food','a device','furniture','a plant','an object'),
    'ar': ('شخصًا','حيوانًا','مركبة','طعامًا','جهازًا','قطعة أثاث','نباتًا','شيئًا'),
    'fr': ('une personne','un animal','un véhicule','de la nourriture','un appareil','un meuble','une plante','un objet'),
    'hi': ('एक व्यक्ति','एक जानवर','एक वाहन','भोजन','एक उपकरण','फर्नीचर','एक पौधा','एक वस्तु'),
    'zh': ('人物','动物','交通工具','食物','设备','家具','植物','物体'),
    'es': ('una persona','un animal','un vehículo','comida','un dispositivo','un mueble','una planta','un objeto'),
    'de': ('einer Person','einem Tier','einem Fahrzeug','Essen','einem Gerät','einem Möbelstück','einer Pflanze','einem Gegenstand'),
}
_CAPTION_CONCEPTS = {
    'a cat': ('قطة','un chat','बिल्ली','猫','un gato','einer Katze'),
    'a dog': ('كلب','un chien','कुत्ते','狗','un perro','einem Hund'),
    'a person': ('شخص','une personne','व्यक्ति','人物','una persona','einer Person'),
    'a car': ('سيارة','une voiture','कार','汽车','un coche','einem Auto'),
    'a truck': ('شاحنة','un camion','ट्रक','卡车','un camión','einem Lastwagen'),
    'a bicycle': ('دراجة','un vélo','साइकिल','自行车','una bicicleta','einem Fahrrad'),
    'a bird': ('طائر','un oiseau','पक्षी','鸟','un pájaro','einem Vogel'),
    'a horse': ('حصان','un cheval','घोड़े','马','un caballo','einem Pferd'),
    'a flower': ('زهرة','une fleur','फूल','花','una flor','einer Blume'),
    'a tree': ('شجرة','un arbre','पेड़','树','un árbol','einem Baum'),
    'a mountain': ('جبل','une montagne','पहाड़','山','una montaña','einem Berg'),
    'a beach': ('شاطئ','une plage','समुद्र तट','海滩','una playa','einem Strand'),
    'a forest': ('غابة','une forêt','जंगल','森林','un bosque','einem Wald'),
    'a building': ('مبنى','un bâtiment','इमारत','建筑物','un edificio','einem Gebäude'),
    'a house': ('خانه','une maison','घर','房子','una casa','einem Haus'),
    'a tree house': ('خانهٔ درختی','une cabane dans les arbres','ट्री हाउस','树屋','una casa del árbol','einem Baumhaus'),
    'a laptop': ('حاسوب محمول','un ordinateur portable','लैपटॉप','笔记本电脑','un portátil','einem Laptop'),
    'a desktop computer': ('رایانهٔ رومیزی','un ordinateur de bureau','डेस्कटॉप कंप्यूटर','台式电脑','un ordenador de sobremesa','einem Desktop-Computer'),
    'a computer monitor': ('شاشة حاسوب','un écran','कंप्यूटर मॉनिटर','电脑显示器','un monitor','einem Bildschirm'),
    'a smartphone': ('هاتف ذكي','un smartphone','स्मार्टफोन','智能手机','un teléfono','einem Smartphone'),
    'a chair': ('كرسي','une chaise','कुर्सी','椅子','una silla','einem Stuhl'),
    'a plate of food': ('طبق طعام','un plat','भोजन','一盘食物','un plato de comida','einem Teller Essen'),
    'a garment': ('قطعة ملابس','un vêtement','कपड़े','服装','una prenda','einem Kleidungsstück'),
    'a dress': ('پیراهن زنانه','une robe','पोशाक','连衣裙','un vestido','einem Kleid'),
    'a shirt': ('پیراهن','une chemise','शर्ट','衬衫','una camisa','einem Hemd'),
    'a skirt': ('دامن','une jupe','स्कर्ट','裙子','una falda','einem Rock'),
    'a factory machine': ('آلة صناعية','une machine industrielle','औद्योगिक मशीन','工业机器','una máquina industrial','einer Industriemaschine'),
    'an airplane': ('طائرة','un avion','हवाई जहाज़','飞机','un avión','einem Flugzeug'),
    'a boat': ('قارب','un bateau','नाव','船','un barco','einem Boot'),
    'an abstract graphic': ('رسم تجريدي','une image abstraite','अमूर्त चित्र','抽象图形','una imagen abstracta','einer abstrakten Grafik'),
    'a backpack': ('کوله‌پشتی','un sac à dos','बैकपैक','背包','una mochila','einem Rucksack'),
    'a handbag': ('کیف دستی','un sac à main','हैंडबैग','手提包','un bolso','einer Handtasche'),
    'a pair of shoes': ('یک جفت کفش','une paire de chaussures','जूते','一双鞋','un par de zapatos','einem Paar Schuhe'),
    'a camera': ('دوربین','un appareil photo','कैमरा','相机','una cámara','einer Kamera'),
    'a watch': ('ساعت مچی','une montre','घड़ी','手表','un reloj','einer Armbanduhr'),
    'a book': ('کتاب','un livre','किताब','书','un libro','einem Buch'),
    'a bottle': ('بطری','une bouteille','बोतल','瓶子','una botella','einer Flasche'),
    'a coffee cup': ('فنجان قهوه','une tasse de café','कॉफी कप','咖啡杯','una taza de café','einer Kaffeetasse'),
    'a sofa': ('مبل','un canapé','सोफ़ा','沙发','un sofá','einem Sofa'),
    'a table': ('میز','une table','मेज़','桌子','una mesa','einem Tisch'),
    'a motorcycle': ('موتورسیکلت','une moto','मोटरसाइकिल','摩托车','una moto','einem Motorrad'),
    'a train': ('قطار','un train','रेलगाड़ी','火车','un tren','einem Zug'),
    'a bus': ('اتوبوس','un bus','बस','公共汽车','un autobús','einem Bus'),
    'a fish': ('ماهی','un poisson','मछली','鱼','un pez','einem Fisch'),
    'a butterfly': ('پروانه','un papillon','तितली','蝴蝶','una mariposa','einem Schmetterling'),
    'a fruit': ('میوه','un fruit','फल','水果','una fruta','einer Frucht'),
    'a pizza': ('پیتزا','une pizza','पिज़्ज़ा','披萨','una pizza','einer Pizza'),
    'a kitchen': ('آشپزخانه','une cuisine','रसोई','厨房','una cocina','einer Küche'),
    'a city street': ('خیابان شهری','une rue','शहर की सड़क','城市街道','una calle','einer Stadtstraße'),
    'a sunset': ('غروب خورشید','un coucher de soleil','सूर्यास्त','日落','una puesta de sol','einem Sonnenuntergang'),
    'a garden': ('باغ','un jardin','बगीचा','花园','un jardín','einem Garten'),
    'a computer chip': ('تراشه رایانه','une puce informatique','कंप्यूटर चिप','电脑芯片','un chip','einem Computerchip'),
    'a robot': ('ربات','un robot','रोबोट','机器人','un robot','einem Roboter'),
}
_CAPTION_LANG_ORDER = ('ar','fr','hi','zh','es','de')
_CAPTION_JOBS = {}
_CAPTION_JOB_LOCK = threading.Lock()
_CAPTION_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix='echo-caption')
_CAPTION_TEXT_VECTORS = None


def _warm_caption_model():
    """Load the local vision model while the visitor is opening the Studio."""
    global _CAPTION_TEXT_VECTORS
    try:
        with openclip._LOCK:
            openclip._load_model()
        _CAPTION_TEXT_VECTORS = openclip._encode_texts(
            ['a photo of ' + name for name in _CAPTION_CONCEPTS])
    except Exception as exc:
        print(f'Echo Lenz caption warmup unavailable: {type(exc).__name__}', flush=True)

def _localized_subject(class_name, language):
    if class_name in _CAPTION_CONCEPTS:
        if language == 'en':
            return class_name
        return _CAPTION_CONCEPTS[class_name][_CAPTION_LANG_ORDER.index(language)]
    if language == 'en':
        return class_name
    keys = tuple(_OBJECT_GROUPS)
    group = next((key for key, members in _OBJECT_GROUPS.items() if class_name in members), None)
    return _OBJECT_WORDS[language][keys.index(group) if group else -1]

def _semantic_caption_subject(raw):
    """Rank explicit visual concepts with the project's offline OpenCLIP model."""
    global _CAPTION_TEXT_VECTORS
    from PIL import Image
    from io import BytesIO
    with Image.open(BytesIO(raw)) as source:
        image = source.convert('RGB')
    vector = openclip.encode_image(image)
    if _CAPTION_TEXT_VECTORS is None:
        _CAPTION_TEXT_VECTORS = openclip._encode_texts(['a photo of ' + name for name in _CAPTION_CONCEPTS])
    scores = vector @ _CAPTION_TEXT_VECTORS.T
    order = scores.argsort()[::-1]
    first, second = float(scores[order[0]]), float(scores[order[1]])
    # Real photographs of cars and people often score around .20, below the
    # old .245 cutoff. Require both an absolute signal and a clear lead.
    if first < .19 or first - second < .015:
        return None
    return list(_CAPTION_CONCEPTS)[int(order[0])]

def _analyze_caption(raw):
    if os.environ.get('POLLINATIONS_API_KEY','').strip():
        try:
            return pollinations_vision.analyze(raw)
        except Exception as exc:
            print('Vision caption unavailable:',type(exc).__name__,flush=True)
    return _semantic_caption_subject(raw)


def _caption_payload(raw, language, result=None):
    if isinstance(result,dict) and result.get('captions'):
        return {'caption':result['captions'].get(language,result['captions']['en']),
                'provider':result['provider'],'category':result['category'],'subject':result['subject'],'service_query':result.get('service_query','')}
    return {'caption':local_caption(raw,language,result),'provider':'local','subject':result,'category':'other'}


def _caption_job(raw):
    key = hashlib.sha256(raw).hexdigest()
    with _CAPTION_JOB_LOCK:
        job = _CAPTION_JOBS.get(key)
        if job is None:
            if len(_CAPTION_JOBS) >= 12:
                oldest = next(iter(_CAPTION_JOBS))
                _CAPTION_JOBS.pop(oldest)
            job = {'raw': raw, 'future': _CAPTION_EXECUTOR.submit(_analyze_caption, raw)}
            _CAPTION_JOBS[key] = job
    return key, job

def local_caption(raw, language='en', subject=None):
    """Describe a detected subject and visible colors without uploading an image."""
    from io import BytesIO
    from PIL import Image
    import colorsys
    with Image.open(BytesIO(raw)) as source:
        image = source.convert('RGB')
        image.thumbnail((96, 96))
        pixels = list(image.getdata())
    if not pixels:
        raise ValueError('invalid_image')
    votes = [0] * 11
    for red, green, blue in pixels[::max(1, len(pixels)//1500)]:
        hue, light, sat = colorsys.rgb_to_hls(red/255, green/255, blue/255)
        if light < .17: idx = 8
        elif light > .86 and sat < .16: idx = 9
        elif sat < .13: idx = 10
        elif .04 < hue < .115 and light < .55: idx = 7
        elif hue < .035 or hue >= .965: idx = 0
        elif hue < .11: idx = 1
        elif hue < .17: idx = 2
        elif hue < .45: idx = 3
        elif hue < .72: idx = 4
        elif hue < .82: idx = 5
        else: idx = 6
        votes[idx] += 1
    ordered = sorted(range(11), key=lambda i: votes[i], reverse=True)
    colors = [i for i in ordered[:2] if votes[i] >= max(1, sum(votes)*.12)] or [ordered[0]]
    saturated = max(range(8), key=lambda i: votes[i])
    if votes[saturated] >= sum(votes)*.08 and saturated not in colors:
        if colors[0] in (8, 9, 10):
            colors = [saturated, colors[0]]
        elif len(colors) > 1 and colors[1] in (8, 9, 10):
            colors[1] = saturated
    names = _COLOR_NAMES[language]
    template, simple, joiner = _CAPTION_WORDS[language]
    color_text = joiner.join(names[i] for i in colors)
    return _clip_caption(template.format(object=_localized_subject(subject, language), colors=color_text) if subject
                         else simple.format(colors=color_text))


def _caption_prompt(scope, language='en'):
    prompt = _CAPTION_REGION if scope == 'region' else _CAPTION_FULL
    if language != 'en':
        prompt = prompt.replace('Use natural English.', f'Use natural {_CAPTION_LANGUAGES[language]}.')
    return prompt


def gemini_caption(raw, mime, scope, language='en'):
    """Ask Gemini to describe image bytes. The prompt contains no title, name, or URL."""
    key = _caption_key()
    if not key:
        raise ValueError('missing_caption_key')
    if not _caption_slots.acquire(timeout=25):
        raise TimeoutError('caption_busy')
    try:
        prompt = _caption_prompt(scope, language)
        name = os.environ.get('GEMINI_CAPTION_MODEL', 'gemini-3.5-flash').strip() or 'gemini-3.5-flash'
        response = requests.post(
            f'https://generativelanguage.googleapis.com/v1beta/models/{name}:generateContent',
            headers={'x-goog-api-key': key},
            json={'contents': [{'role': 'user', 'parts': [
                {'inline_data': {'mime_type': mime, 'data': base64.b64encode(raw).decode()}},
                {'text': prompt},
            ]}], 'generationConfig': {'temperature': 0.2, 'maxOutputTokens': 128, 'thinkingConfig': {'thinkingBudget': 0}}},
            timeout=(10, 45))
        if response.status_code in (401, 403, 429) or response.status_code >= 400:
            raise requests.HTTPError('caption_rejected', response=response)
        data = response.json()
        parts = data['candidates'][0]['content']['parts']
        return _clip_caption(''.join(part.get('text', '') for part in parts if not part.get('thought')))
    finally:
        _caption_slots.release()


def openrouter_caption(raw, mime, scope, language='en'):
    """Ask the free OpenRouter vision model to describe image bytes."""
    key = _openrouter_key()
    if not key:
        raise ValueError('missing_caption_key')
    if not _OPENROUTER_MODEL.endswith(':free'):
        raise ValueError('invalid_model')
    if not _caption_slots.acquire(timeout=25):
        raise TimeoutError('caption_busy')
    try:
        response = requests.post(
            'https://openrouter.ai/api/v1/chat/completions',
            headers={'Authorization': 'Bearer ' + key},
            json={'model': _OPENROUTER_MODEL, 'temperature': 0.2, 'max_tokens': 128,
                  'reasoning': {'enabled': False}, 'messages': [{'role': 'user', 'content': [
                {'type': 'text', 'text': _caption_prompt(scope, language)},
                {'type': 'image_url', 'image_url': {'url': f'data:{mime};base64,{base64.b64encode(raw).decode()}'}},
            ]}]},
            timeout=(10, 40))
        if response.status_code >= 400:
            raise requests.HTTPError('caption_rejected', response=response)
        message = response.json()['choices'][0]['message']
        content = message.get('content') or ''
        if isinstance(content, list):
            content = ''.join(part.get('text', '') for part in content if isinstance(part, dict) and not part.get('reasoning'))
        return _clip_caption(content)
    finally:
        _caption_slots.release()


def _cloudflare_stream_caption(text):
    """The non-streaming Moondream result is empty; the caption arrives in SSE chunks."""
    latest = ''
    for line in text.splitlines():
        if not line.startswith('data:'):
            continue
        payload = line[5:].strip()
        if not payload or payload == '[DONE]':
            continue
        try:
            event = json.loads(payload)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        found = []
        chunk = event.get('chunk')
        if isinstance(chunk, dict) and isinstance(chunk.get('caption'), str):
            found.append(chunk['caption'])
        result = event.get('response')
        if isinstance(result, dict) and isinstance(result.get('caption'), str):
            found.append(result['caption'])
        elif isinstance(result, str):
            found.append(result)
        caption = next((item for item in reversed(found) if item.strip()), '')
        if caption:
            latest = caption
    return latest


def _translate_caption(text, language):
    if language == 'en':
        return text
    instruction = (f'Translate this image caption into {_CAPTION_LANGUAGES[language]}. '
                   'Preserve only visible facts. Return only the translated caption: ' + text)
    key = _openrouter_key()
    if key:
        try:
            response = requests.post(
                'https://openrouter.ai/api/v1/chat/completions',
                headers={'Authorization': 'Bearer ' + key},
                json={'model': _OPENROUTER_MODEL, 'temperature': 0.1, 'max_tokens': 128,
                      'reasoning': {'enabled': False},
                      'messages': [{'role': 'user', 'content': instruction}]},
                timeout=(8, 35))
            response.raise_for_status()
            answer = response.json()['choices'][0]['message']['content']
            return _clip_caption(answer)
        except (requests.RequestException, ValueError, KeyError, TypeError, IndexError):
            pass
    account, token = _cloudflare_account(), _cloudflare_token()
    if account and token:
        response = requests.post(
            f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/meta/llama-3.1-8b-instruct-fp8',
            headers={'Authorization': 'Bearer ' + token},
            json={'messages': [{'role': 'user', 'content': instruction}], 'max_tokens': 128},
            timeout=(8, 35))
        response.raise_for_status()
        body = response.json()
        if body.get('success') is True:
            return _clip_caption(body['result']['response'])
    raise ValueError('caption_translation_unavailable')


def cloudflare_caption(raw, mime, scope, language='en'):
    """Ask the free Cloudflare vision model to caption image bytes."""
    account, token = _cloudflare_account(), _cloudflare_token()
    if not account or not token:
        raise ValueError('missing_caption_key')
    if _CLOUDFLARE_MODEL != '@cf/moondream/moondream3.1-9B-A2B':
        raise ValueError('invalid_model')
    if not _caption_slots.acquire(timeout=25):
        raise TimeoutError('caption_busy')
    try:
        response = requests.post(
            f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{_CLOUDFLARE_MODEL}',
            headers={'Authorization': 'Bearer ' + token},
            json={'task': 'caption', 'caption_length': 'short', 'max_tokens': 64, 'temperature': 0.2,
                  'stream': True, 'image': f'data:{mime};base64,{base64.b64encode(raw).decode()}'},
            timeout=(10, 40))
        if response.status_code >= 400:
            raise requests.HTTPError('caption_rejected', response=response)
        payload = response.content or b''
        if payload.lstrip().startswith(b'data:'):
            return _translate_caption(_clip_caption(_cloudflare_stream_caption(payload.decode('utf-8', 'replace'))), language)
        body = response.json()
        result = body.get('result') if isinstance(body, dict) else None
        if not isinstance(body, dict) or body.get('success') is False or not isinstance(result, dict):
            raise requests.HTTPError('caption_rejected', response=response)
        return _translate_caption(_clip_caption(result.get('caption')), language)
    finally:
        _caption_slots.release()


def _caption_failure(exc, source='provider'):
    if isinstance(exc, (TimeoutError, requests.Timeout)):
        return 'timeout'
    if isinstance(exc, requests.HTTPError):
        code = exc.response.status_code if exc.response is not None else 0
        if code == 429:
            return 'rate_limit'
        if code in (401, 403):
            return 'unauthorized'
        if code in (400, 413, 422):
            return 'invalid_image'
        return 'provider'
    if isinstance(exc, ValueError) and str(exc) in {'invalid_image', 'file_too_large', 'missing_caption_key', 'empty_caption'}:
        return str(exc)
    if isinstance(exc, requests.RequestException):
        return 'provider' if source == 'provider' else 'download'
    return 'unavailable'


def _caption_result(exc, source='provider', exhausted=False):
    result = {'caption': None, 'fallback': True, 'reason': _caption_failure(exc, source)}
    if exhausted:
        result['exhausted'] = True
    return result


def _caption_providers():
    providers = []
    if _caption_key():
        providers.append(gemini_caption)
    if _openrouter_key():
        providers.append(openrouter_caption)
    if _cloudflare_account() and _cloudflare_token():
        providers.append(cloudflare_caption)
    return providers


def caption(payload):
    try:
        scope = payload.get('scope') if payload.get('scope') in ('full', 'region') else 'full'
        language = payload.get('language') if payload.get('language') in _CAPTION_LANGUAGES else 'en'
        if isinstance(payload.get('image'), str) and payload.get('image'):
            raw, mime = _image_from_data_url(payload['image'])
        elif isinstance(payload.get('url'), str) and payload.get('url'):
            raw, mime = _image_from_url(payload['url'])
        else:
            raise ValueError('invalid_image')
    except Exception as exc:
        return _caption_result(exc, 'image')
    if os.environ.get('CAPTION_PROVIDER', 'local').strip().lower() != 'remote':
        try:
            key, job = _caption_job(raw)
            subject = None
            if job['future'].done():
                try:
                    subject = job['future'].result()
                except Exception:
                    pass
            return {**_caption_payload(raw,language,subject),
                    'pending':not job['future'].done(),'caption_id':key}
        except Exception as exc:
            return _caption_result(exc, 'image')
    providers = _caption_providers()
    if not providers:
        return {'caption': None, 'fallback': True}
    continued = {'rate_limit', 'timeout', 'provider', 'unauthorized', 'missing_caption_key', 'empty_caption', 'invalid_model'}
    for index, provider in enumerate(providers):
        try:
            return {'caption': provider(raw, mime, scope, language)}
        except Exception as exc:
            reason = _caption_failure(exc, 'provider')
            if reason not in continued or index == len(providers) - 1:
                return _caption_result(exc, 'provider', exhausted=index > 0)
    return {'caption': None, 'fallback': True, 'exhausted': True}


def cloudflare_token():
    key = os.environ.get('CLOUDFLARE_API_TOKEN', '').strip()
    if key:
        return key
    path = ROOT / '.env'
    if path.is_file():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith('CLOUDFLARE_API_TOKEN='):
                return line.split('=', 1)[1].strip().strip('"').strip("'")
    return ''


def _local_project_answer(message):
    """Answer documented project questions when remote chat providers fail."""
    lower = message.casefold()
    persian = bool(re.search(r'[\u0600-\u06ff]', message))
    topics = (
        (('team', 'members', 'who made', 'تیم', 'اعضا', 'سازنده'),
         'The Echo Lenz team covers product experience, computer vision, and search engineering. Individual member names have not been provided in the project files.',
         'تیم Echo Lenz روی تجربهٔ محصول، بینایی ماشین و مهندسی جست‌وجو کار می‌کند. نام اعضا در فایل‌های پروژه ثبت نشده است.'),
        (('blend', 'compose', 'combine', 'wear', 'dress', 'outfit', 'تلفیق', 'ترکیب', 'لباس', 'بپوش'),
         'Blend Images accepts two to four photos and an instruction. Composition and clothing edits use the configured Pollinations FLUX.2 Klein API.',
         'بخش تلفیق دو تا چهار عکس و یک دستور متنی می‌گیرد. تلفیق و ویرایش لباس از API تنظیم‌شدهٔ Pollinations FLUX.2 Klein استفاده می‌کند.'),
        (('face', 'extra', 'eyebrow', 'eye', 'nose', 'چهره', 'صورت', 'ابرو', 'بینی', 'چشم'),
         'Extra lets you choose facial features, creates a portrait, and can search visually similar images after you approve the web upload. It does not identify a real person.',
         'در Extra می‌توان اجزای صورت را انتخاب کرد، تصویر چهره ساخت و پس از اجازهٔ آپلود، عکس‌های شبیه را جست‌وجو کرد. این قابلیت هویت اشخاص واقعی را شناسایی نمی‌کند.'),
        (('search', 'similar', 'serp', 'model', 'جست', 'عکس مشابه', 'مدل'),
         'Search Model uses an online image-search provider. Echo Lenz Simple compares the bundled local photo collection. Local result cards appear only when their measured match index is above 60; otherwise web results are shown when upload permission and the provider are available.',
         'Search Model از سرویس جست‌وجوی تصویری اینترنتی استفاده می‌کند. Echo Lenz Simple تصاویر مجموعهٔ محلی را مقایسه می‌کند. نتیجهٔ محلی فقط وقتی شاخص تطبیق اندازه‌گیری‌شده بالای ۶۰ باشد نمایش داده می‌شود؛ در غیر این صورت، با اجازهٔ آپلود و دسترسی سرویس، نتایج وب نمایش داده می‌شوند.'),
        (('caption', 'report', 'download', 'زیرنویس', 'کپشن', 'گزارش', 'دانلود'),
         'Echo Lenz describes uploaded images locally and offers results as JPEG, HTML, PDF, TXT, and JSON reports.',
         'Echo Lenz تصویرهای ورودی را به‌صورت محلی توصیف می‌کند و گزارش نتایج را به قالب‌های JPEG، HTML، PDF، TXT و JSON ارائه می‌دهد.'),
        (('privacy', 'upload', 'location', 'حریم', 'آپلود', 'مکان'),
         'Local comparison stays on this computer. Internet image search sends a selected image to the configured provider only after upload permission. Location sharing also requires a separate user action.',
         'مقایسهٔ محلی روی همین رایانه انجام می‌شود. جست‌وجوی اینترنتی فقط پس از اجازهٔ آپلود، تصویر انتخابی را به سرویس جست‌وجو می‌فرستد. اشتراک مکان نیز اقدام جداگانهٔ کاربر را لازم دارد.'),
    )
    answer = next(((fa if persian else en) for words, en, fa in topics if any(word in lower for word in words)), None)
    if not answer:
        answer = ('می‌توانم دربارهٔ جست‌وجوی تصویری، تلفیق تصاویر، Extra، کپشن، خروجی‌ها و نقش‌های تیم توضیح بدهم.' if persian else
                  'I can explain the image search, blending, Extra face builder, captions, reports, and team roles.')
    return {'answer': answer, 'provider': 'local_guide'}


def chat(payload):
    key = cloudflare_token()
    backup_key = _openrouter_key()
    message = payload.get('message')
    if not isinstance(message, str) or not 0 < len(message.strip()) <= 4000:
        raise ValueError('invalid_message')
    messages = []
    history = payload.get('history', [])
    if not isinstance(history, list):
        raise ValueError('invalid_history')
    for item in history[-12:]:
        if isinstance(item, dict) and item.get('role') in ('user', 'model') and isinstance(item.get('text'), str):
            messages.append({'role': 'assistant' if item['role'] == 'model' else 'user',
                             'content': item['text'][:4000]})
    context = ('You are the Echo Lenz project assistant. Answer in the question language. '
               'Search Model uses a temporary image upload and SerpAPI Google Lens visual matches; SearchAPI is an alternate provider. '
               'Text Search uses the local OpenCLIP image index and also sends the same words to Google Images through the selected SerpApi or SearchAPI provider. '
               'Image Search compares a full image or selected region with the bundled local OpenCLIP photo index. '
               'Blend Images accepts two to four photos and a scene instruction. It creates a composed image and searches for related photos. Image composition and clothing edits use Pollinations FLUX.2 Klein. '
               'A separate manual comparison collection can compare user-selected photos by color and structure. Results are limited to six per available source. '
               'The Echo site pet reacts to searches and opens this chat. Captions use Pollinations vision with seven languages and explicit subject categories; a local caption is the offline fallback. '
               'Extra creates a configurable face portrait for visual image search; it is not identity recognition. Local match cards use relevance filtering in the local model. '
               'Manual crop, seven website languages and JPEG/HTML/PDF/TXT/JSON reports are supported. '
               'Team roles are product experience, computer vision and search engineering; individual names are unspecified. '
               'Do not invent team biographies, performance numbers or unsupported features.')
    account_id = os.environ.get('CLOUDFLARE_ACCOUNT_ID', 'cb316fe1a3c0c4e934cd4364d3235ef0').strip()
    name = os.environ.get('CLOUDFLARE_AI_MODEL', '@cf/meta/llama-3.1-8b-instruct-fp8').strip()
    content = [{'role': 'system', 'content': context}, *messages,
               {'role': 'user', 'content': message}]
    if key and re.fullmatch(r'[a-f0-9]{32}', account_id) and name == '@cf/meta/llama-3.1-8b-instruct-fp8':
        try:
            response = requests.post(
                f'https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{name}',
                headers={'Authorization': f'Bearer {key}'},
                json={'messages': content, 'max_tokens': 600}, timeout=(3, 10))
            response.raise_for_status()
            data = response.json()
            answer = data.get('result', {}).get('response') if isinstance(data.get('result'), dict) else None
            if data.get('success') is True and isinstance(answer, str) and answer.strip():
                return {'answer': answer.strip(), 'provider': 'cloudflare'}
        except (requests.RequestException, ValueError, KeyError, TypeError):
            pass
    if os.environ.get('POLLINATIONS_API_KEY','').strip():
        try:
            return {'answer':pollinations_vision.chat(content),'provider':'pollinations'}
        except (requests.RequestException,ValueError,KeyError,TypeError):
            pass
    if backup_key:
        try:
            response = requests.post(
                'https://openrouter.ai/api/v1/chat/completions',
                headers={'Authorization': 'Bearer ' + backup_key},
                json={'model': _OPENROUTER_MODEL, 'messages': content,
                      'max_tokens': 600, 'reasoning': {'enabled': False}}, timeout=(2, 4))
            response.raise_for_status()
            data = response.json()
            answer = data.get('choices', [{}])[0].get('message', {}).get('content', '')
            if isinstance(answer, str) and answer.strip():
                return {'answer': answer.strip(), 'provider': 'openrouter'}
        except (requests.RequestException, ValueError, KeyError, TypeError):
            pass
    return _local_project_answer(message)


def _jina_indexed():
    try:
        return jina.collection_status()['compatible']
    except ValueError:
        return 0


class Handler(BaseHTTPRequestHandler):
    server_version = 'EchoLenz/1.0'

    def allowed(self):
        return (self.headers.get('Origin') in ORIGINS | {None} and
                self.headers.get('Host') in {f'127.0.0.1:{PORT}', f'localhost:{PORT}'})

    def send(self, status, value, content_type='application/json; charset=utf-8', cache_control='no-store'):
        body = json.dumps(value).encode() if isinstance(value, dict) else value
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', cache_control)
        origin = self.headers.get('Origin')
        if origin in ORIGINS:
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Vary', 'Origin')
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_OPTIONS(self):
        if not self.allowed():
            return self.send(403, {'error': 'origin_not_allowed'})
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', self.headers.get('Origin', f'http://127.0.0.1:{PORT}'))
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        if not self.allowed():
            return self.send(403, {'error': 'origin_not_allowed'})
        path = urlsplit(self.path).path
        if path == '/report-image':
            try:
                url = parse_qs(urlsplit(self.path).query).get('url', [''])[0]
                image, mime = report_image(url)
                return self.send(200, image, mime)
            except (ValueError, requests.RequestException):
                return self.send(404, {'detail': {'error': 'report_image_unavailable'}})
        if path.startswith('/jina-image/'):
            try:
                return self.send(200, jina.image_file(path[len('/jina-image/'):]).read_bytes(), 'image/jpeg')
            except (ValueError, OSError):
                return self.send(404, {'detail': {'error': 'not_found'}})
        if path.startswith('/dataset-image/'):
            try:
                return self.send(200, openclip.image_path(path[len('/dataset-image/'):]).read_bytes(),
                                  'image/jpeg', 'public, max-age=86400')
            except (openclip.LocalSearchError, OSError):
                return self.send(404, {'detail': {'error': 'not_found'}})
        if path == '/random-image':
            try:
                return self.send(200, random_photo())
            except (requests.RequestException, ValueError):
                return self.send(503, {'detail': {'error': 'random_photo_unavailable'}})
        if path == '/health':
            local_index = openclip.status()
            return self.send(200, {'status': 'ok', 'service': 'echo-lenz-original-model',
                                   'build': 'echo-lenz-idea-restored-2026-12-01-face-v65', 'search_configured': bool(model.api1 or _serpapi_key()), 'chat_configured': True, 'chat_remote_configured': bool(os.environ.get('POLLINATIONS_API_KEY') or cloudflare_token() or _openrouter_key()), 'jina_configured': bool(os.environ.get('JINA_API_KEY', '').strip()), 'jina_collection': jina.COLLECTION, 'jina_indexed': _jina_indexed(), 'visual_index_ready': (ROOT/'data/local-dinov2/approved-fusion.json').is_file(), 'openclip_ready': local_index['ready'], 'openclip_indexed': local_index['indexed'], 'openclip_model': local_index['model'], 'upload_provider': os.environ.get('UPLOAD_PROVIDER','ephemeral'), 'fallback_configured': bool(os.environ.get('IMGBB_API_KEY'))})
        if path == '/site-stats':
            return self.send(200, site_stats())
        if path == '/caption-status':
            query = parse_qs(urlsplit(self.path).query)
            key = query.get('id', [''])[0]
            language = query.get('language', ['en'])[0]
            if not re.fullmatch(r'[0-9a-f]{64}', key) or language not in _CAPTION_LANGUAGES:
                return self.send(400, {'error': 'invalid_caption_request'})
            with _CAPTION_JOB_LOCK:
                job = _CAPTION_JOBS.get(key)
            if job is None:
                return self.send(404, {'error': 'caption_expired'})
            if not job['future'].done():
                return self.send(200, {'pending': True})
            try:
                subject = job['future'].result()
                return self.send(200, {'pending': False, **_caption_payload(job['raw'],language,subject)})
            except Exception:
                return self.send(200, {'pending': False,
                                       'caption': local_caption(job['raw'], language),
                                       'provider': 'local'})
        if re.fullmatch(r'/assets/embedded/image-[0-9a-f]{16}\.(?:png|jpg|webp|gif|svg)', path):
            target = ROOT / 'site' / path.lstrip('/')
            if not target.is_file():
                return self.send(404, {'error': 'asset_not_found'})
            mime = {'.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.gif': 'image/gif', '.svg': 'image/svg+xml'}
            return self.send(200, target.read_bytes(), mime[target.suffix])
        if path in ('/assets/team-artin.jpeg', '/assets/team-sobhan.jpeg', '/assets/team-zeynab.jpeg', '/assets/team-ilmah.jpeg'):
            return self.send(200, (ROOT / 'site' / path.lstrip('/')).read_bytes(), 'image/jpeg')
        if path == '/assets/studio-transparent-art.png':
            return self.send(200, (ROOT / 'site/assets/studio-transparent-art.png').read_bytes(), 'image/png')
        if path in ('/assets/portrait-style-reference.png', '/assets/portrait-woman-reference.png', '/assets/portrait-man-hd.jpg', '/assets/portrait-woman-hd.jpg'):
            return self.send(200, (ROOT / 'site' / path.lstrip('/')).read_bytes(), 'image/jpeg' if path.endswith('.jpg') else 'image/png')
        if path == '/assets/echo-display.ttf':
            return self.send(200, (ROOT / 'site/assets/echo-display.ttf').read_bytes(), 'font/ttf')
        if path == '/assets/search-soft-calm-v7.mp3':
            return self.send(200, (ROOT / 'site/assets/search-soft-calm-v7.mp3').read_bytes(), 'audio/mpeg')
        if path == '/assets/face-presets/manifest.json' or re.fullmatch(r'/assets/face-presets/[a-f0-9]{16}\.jpg', path):
            target = ROOT / 'site' / path.lstrip('/')
            if not target.is_file():
                return self.send(404, {'error': 'preset_not_found'})
            return self.send(200, target.read_bytes(), 'application/json; charset=utf-8' if path.endswith('.json') else 'image/jpeg')
        if path in ('/location-share.js', '/extra-face.js', '/face-presets.js', '/face-renderer.js', '/search-categories.js', '/nearby-places.js'):
            return self.send(200, (ROOT / 'site' / path.lstrip('/')).read_bytes(), 'text/javascript; charset=utf-8')
        if path in ('/extra-face.css', '/studio-polish.css'):
            return self.send(200, (ROOT / 'site' / path.lstrip('/')).read_bytes(), 'text/css; charset=utf-8')
        if path in ('/', '/index.html'):
            return self.send(200, (ROOT / 'site/index.html').read_bytes(), 'text/html; charset=utf-8')
        return self.send(404, {'error': 'not_found'})

    def do_POST(self):
        if not self.allowed():
            return self.send(403, {'error': 'origin_not_allowed'})
        path = urlsplit(self.path).path
        if path not in ('/place-route', '/nearby-places', '/search', '/chat', '/caption', '/compose-image', '/face-portrait', '/semantic-similarity', '/text-search', '/local-search', '/site-stats',
                        '/internet-search', '/experimental/local-search',
                        '/experimental/visual-similarity'):
            return self.send(404, {'error': 'not_found'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_BODY:
                return self.send(413, {'detail': {'error': 'file_too_large'}})
            self.connection.settimeout(180)
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError('invalid_request')
            if path in ('/nearby-places', '/place-route'):
                return self.send(200, (nearby_places.route if path == '/place-route' else nearby_places.nearby)(payload, model.api1))
            if path == '/site-stats':
                category = payload.get('category')
                if category not in _stats_categories:
                    return self.send(400, {'error': 'invalid_category'})
                return self.send(200, site_stats(category))
            if path == '/caption':
                return self.send(200, caption(payload))
            if path == '/compose-image':
                return self.send(200, compose_image(payload))
            if path == '/face-portrait':
                return self.send(200, face_portrait(payload))
            if path == '/semantic-similarity':
                return self.send(200, semantic_similarity(payload))
            if path == '/text-search':
                return self.send(200, text_search(payload))
            if path == '/internet-search':
                return self.send(200, internet_text_search(payload))
            if path == '/local-search':
                return self.send(200, local_search(payload))
            if path == '/experimental/local-search':
                return self.send(200, experimental_local_search(payload))
            if path == '/experimental/visual-similarity':
                return self.send(200, experimental_visual_similarity(payload))
            return self.send(200, search(payload) if path == '/search' else chat(payload))
        except fal_images.FalImageError as exc:
            return self.send(502, {'detail': {'error': str(exc)}})
        except RuntimeError as exc:
            return self.send(502, {'detail': {'error': 'upload_failed', 'message': str(exc)[:180]}})
        except requests.Timeout as exc:
            stage = 'upload_timeout' if getattr(exc.request, 'url', '').startswith('https://freeimage.host/') else 'provider_timeout'
            print('Search timeout:', stage, flush=True)
            return self.send(504, {'detail': {'error': stage}})
        except requests.HTTPError as exc:
            code = exc.response.status_code if exc.response is not None else 502
            error = 'provider_unauthorized' if code in (401, 403) else 'provider_quota' if code == 429 else 'provider_error'
            return self.send(429 if code == 429 else 502, {'detail': {'error': error}})
        except requests.RequestException:
            return self.send(502, {'detail': {'error': 'provider_connection_failed'}})
        except openclip.LocalSearchError as exc:
            status = 503 if exc.code in {'index_unavailable', 'invalid_index', 'model_unavailable'} else 400
            return self.send(status, {'detail': {'error': exc.code, 'message': exc.message}})
        except ValueError as exc:
            if path == '/face-portrait':
                code = str(exc)
                if re.fullmatch(r'(?:pollinations|gemini)_[a-z0-9_]+', code):
                    return self.send(502, {'detail': {'error': code}})
            if path == '/compose-image':
                code = str(exc)
                return self.send(503 if code in {'missing_image_generation_key', 'try_on_requires_image_api', 'try_on_image_unavailable'} else 502 if code == 'image_generation_empty' else 400,
                                 {'detail': {'error': code}})
            if path in ('/text-search', '/internet-search') and str(exc) in {'empty_query', 'query_too_long', 'invalid_provider', 'invalid_request'}:
                return self.send(400, {'detail': {'error': str(exc)}})
            if path == '/chat' and str(exc) == 'missing_cloudflare_token':
                return self.send(503, {'detail': {'error': 'missing_cloudflare_token'}})
            return self.send(400, {'detail': {'error': 'invalid_request_or_credentials'}})
        except (OSError, KeyError, IndexError, TypeError):
            return self.send(502, {'detail': {'error': 'unexpected_provider_response'}})

    def log_message(self, fmt, *args):
        # Do not log request contents, provider URLs or credentials.
        print('Echo Lenz: local request completed.', flush=True)


def create_server():
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    _CAPTION_EXECUTOR.submit(_warm_caption_model)
    return server


if __name__ == '__main__':
    print(f'Echo Lenz API ready at http://127.0.0.1:{PORT}', flush=True)
    create_server().serve_forever()
