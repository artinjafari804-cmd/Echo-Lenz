"""Check configured API credentials without displaying any secret values."""
import concurrent.futures
import os
from pathlib import Path

import requests

root = Path(__file__).resolve().parents[2]
for line in (root / '.env').read_text(encoding='utf-8-sig').splitlines():
    if '=' in line and not line.lstrip().startswith('#'):
        name, value = line.split('=', 1)
        os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


def check(name, key_name, method, url, **kwargs):
    key = os.environ.get(key_name, '').strip()
    if not key:
        return name, 'missing_key'
    try:
        response = requests.request(method, url, timeout=(5, 20), **kwargs)
        if response.status_code in (401, 403):
            return name, f'auth_or_permission_error_{response.status_code}'
        if response.status_code == 429:
            return name, 'quota_or_rate_limit_429'
        if response.status_code >= 400:
            return name, f'http_error_{response.status_code}'
        data = response.json()
        if isinstance(data, dict) and data.get('success') is False:
            return name, 'provider_rejected_request'
        if isinstance(data, dict) and data.get('error'):
            return name, 'provider_error'
        return name, 'responding'
    except requests.RequestException as exc:
        return name, f'network_unreachable_{type(exc).__name__}'
    except ValueError:
        return name, 'invalid_response'


def probes():
    account = os.environ.get('CLOUDFLARE_ACCOUNT_ID', '').strip()
    model = os.environ.get('CLOUDFLARE_AI_MODEL', '@cf/meta/llama-3.1-8b-instruct-fp8').strip()
    return [
        ('SerpApi', 'SERPAPI_API_KEY', 'GET', 'https://serpapi.com/search',
         {'params': {'engine': 'google_images', 'q': 'portrait photograph', 'api_key': os.environ.get('SERPAPI_API_KEY', '')}}),
        ('SearchAPI', 'SEARCHAPI_API_KEY', 'GET', 'https://www.searchapi.io/api/v1/search',
         {'params': {'engine': 'google_images', 'q': 'portrait photograph'},
          'headers': {'Authorization': 'Bearer ' + os.environ.get('SEARCHAPI_API_KEY', '')}}),
        ('Gemini image model', 'GEMINI_CAPTION_API_KEY', 'GET',
         'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-image',
         {'headers': {'x-goog-api-key': os.environ.get('GEMINI_API_KEY') or os.environ.get('GEMINI_CAPTION_API_KEY', '')}}),
        ('Cloudflare token', 'CLOUDFLARE_API_TOKEN', 'GET',
         (f'https://api.cloudflare.com/client/v4/accounts/{account}/tokens/verify'
          if os.environ.get('CLOUDFLARE_API_TOKEN', '').startswith('cfat_')
          else 'https://api.cloudflare.com/client/v4/user/tokens/verify'),
         {'headers': {'Authorization': 'Bearer ' + os.environ.get('CLOUDFLARE_API_TOKEN', '')}}),
        ('Cloudflare chat model', 'CLOUDFLARE_API_TOKEN', 'POST',
         f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}',
         {'headers': {'Authorization': 'Bearer ' + os.environ.get('CLOUDFLARE_API_TOKEN', '')},
          'json': {'messages': [{'role': 'user', 'content': 'Say OK.'}], 'max_tokens': 8}}),
        ('OpenRouter chat', 'OPENROUTER_API_KEY', 'GET', 'https://openrouter.ai/api/v1/auth/key',
         {'headers': {'Authorization': 'Bearer ' + os.environ.get('OPENROUTER_API_KEY', '')}}),
        ('OpenRouter configured model', 'OPENROUTER_API_KEY', 'POST',
         'https://openrouter.ai/api/v1/chat/completions',
         {'headers': {'Authorization': 'Bearer ' + os.environ.get('OPENROUTER_API_KEY', '')},
          'json': {'model': 'nvidia/nemotron-3.5-super-vl:free',
                   'messages': [{'role': 'user', 'content': 'Say OK.'}], 'max_tokens': 8}}),
    ]


with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    future_to_name = {pool.submit(check, name, key, method, url, **params): name
                      for name, key, method, url, params in probes()}
    for future in concurrent.futures.as_completed(future_to_name):
        name, status = future.result()
        print(f'{name}: {status}', flush=True)
