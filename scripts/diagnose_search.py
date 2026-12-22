"""Diagnose Echo Lenz external provider connectivity without exposing credentials.
Runs live requests only with your approval; may use API quota.
"""
import os
import sys
import json
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines() if (ROOT / '.env').exists() else []:
    if '=' in line and not line.lstrip().startswith('#'):
        k, v = line.split('=', 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

# This is a public image hosted by Wikimedia Commons; use a public sample only.
IMAGE_URL = 'https://upload.wikimedia.org/wikipedia/commons/3/3f/Fronalpstock_big.jpg'

def report(stage, status, **details):
    print(json.dumps({'step': stage, 'status': status, **details}, ensure_ascii=False), flush=True)

def attempt(label, func):
    try:
        func()
    except requests.exceptions.Timeout:
        report(label, 'TIMEOUT', advice='Try a different network, VPN route, or proxy')
    except requests.exceptions.SSLError:
        report(label, 'SSL_ERROR', advice='Check Windows date, HTTPS proxy, certificate settings')
    except requests.exceptions.ConnectionError:
        report(label, 'CONNECTION_ERROR', advice='Check internet access, DNS, firewall or proxy')
    except requests.exceptions.HTTPError as ex:
        status = ex.response.status_code if ex.response is not None else 'unknown'
        report(label, 'HTTP_ERROR', http_status=status, advice='401/403: key/permission; 429: quota/rate limit; 5xx: service')
    except (ValueError, KeyError) as ex:
        report(label, 'BAD_RESPONSE', error_type=type(ex).__name__)

def check_host(host):
    def check():
        r = requests.get('https://' + host + '/', timeout=(5, 10))
        # HTTP response even if 403 indicates network connectivity
        report(host, 'REACHABLE', http_status=r.status_code)
    attempt(host, check)

def searchapi():
    key = os.environ.get('SEARCHAPI_API_KEY', '').strip()
    if not key:
        report('searchapi_live', 'MISSING_KEY')
        return
    def check():
        r = requests.get('https://www.searchapi.io/api/v1/search',
            headers={'Authorization': 'Bearer ' + key},
            params={'engine':'google_lens', 'search_type':'visual_matches', 'url': IMAGE_URL},
            timeout=(10, 45))
        r.raise_for_status()
        data = r.json()
        if 'error' in data:
            report('searchapi_live', 'PROVIDER_ERROR', error='search_api_error')
            return
        report('searchapi_live', 'OK', matches=len(data.get('visual_matches', [])))
    attempt('searchapi_live', check)

def main():
    print('Echo Lenz search diagnostics. No API keys will be printed.')
    for host in ['freeimage.host', 'www.searchapi.io', 'serpapi.com']:
        check_host(host)
    print('SearchAPI can be tested with a PUBLIC image URL without uploading a file.')
    print('This uses your SearchAPI quota. Continue? [y/N] ', end='', flush=True)
    if input().strip().lower() == 'y':
        searchapi()
    else:
        report('searchapi_live', 'SKIPPED')
    print('For a local photo upload test run: python scripts/check_live_search.py')

if __name__ == '__main__':
    main()
