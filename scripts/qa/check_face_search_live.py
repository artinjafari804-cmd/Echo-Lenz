"""Verify the face-builder's trait query returns real-photo candidates."""
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'scripts'))
import server

query = ('real person photographic face portrait oval face warm tan skin almond eyes '
         'arched eyebrows straight nose natural lips curly brown hair '
         '-illustration -drawing -cartoon -anime -avatar')
result = server.internet_text_search({'query': query, 'provider': 'serpapi', 'top_k': 6})
rows = result.get('results') or []
print('provider:', result.get('provider'))
print('count:', len(rows))
print('error:', result.get('error'))
print('with_images:', sum(bool(row.get('thumbnail_url') or row.get('media_url')) for row in rows))
