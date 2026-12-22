import sys,hashlib,base64,json
from pathlib import Path
root=Path.cwd();sys.path.insert(0,str(root/'scripts'));import server
samples=[server.random_photo(),server.random_photo()];hashes=[hashlib.sha256(base64.b64decode(s['image'].split(',',1)[1])).hexdigest() for s in samples];assert hashes[0]!=hashes[1]
result=server.search({'image':samples[0]['image'],'mode':'full','provider':'searchapi','consent':True});assert len(result['results'])>=6
(root/'docs/live-random-search-v47.json').write_text(json.dumps({'different_random_images':True,'provider':result['provider'],'results':len(result['results'][:6]),'search_method':result['search_method']},indent=2),encoding='utf8');print('LIVE RANDOM + VISUAL WEB SEARCH PASS',result['provider'],len(result['results'][:6]),flush=True)
