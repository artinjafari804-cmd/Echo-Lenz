"""Probe the real configured chat path without printing private content."""
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'scripts'))
import server
import requests

result = server.chat({'message': 'In one short sentence, what is Echo Lenz?'})
print('chat_provider:', result.get('provider'))
print('has_answer:', bool(result.get('answer')))
key = server._openrouter_key()
if key:
    try:
        for model_name in (server._OPENROUTER_MODEL, 'openrouter/free'):
            response = requests.post('https://openrouter.ai/api/v1/chat/completions',
                                     headers={'Authorization': 'Bearer ' + key},
                                     json={'model': model_name,
                                           'messages': [{'role': 'user', 'content': 'Say OK.'}],
                                           'max_tokens': 20}, timeout=(5, 25))
            print('openrouter_model:', model_name)
            print('openrouter_model_http:', response.status_code)
            if response.ok:
                data = response.json()
                print('openrouter_model_answer:', bool(data.get('choices', [{}])[0].get('message', {}).get('content')))
            else:
                data = response.json()
                error = data.get('error') or {}
                print('openrouter_error_code:', error.get('code') if isinstance(error, dict) else 'provider_error')
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        print('openrouter_model_check:', type(error).__name__)
