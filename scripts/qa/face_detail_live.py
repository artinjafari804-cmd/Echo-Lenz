import sys,json,time
from pathlib import Path
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'scripts'));import server
features={'gender':'woman','face':'oval','skin':'#f3c4a4','eyes':'almond','brows':'soft','nose':'small','mouth':'soft','hair':'long','hairColor':'#5b342b','eyeColor':'brown','hairTexture':'wavy','expression':'gentle smile'}
query='real photographic woman portrait "light skin" oval face almond eyes soft eyebrows small nose natural lips long brown hair -illustration -drawing -cartoon -anime -avatar -ai -generated -prompt'
start=time.monotonic();data=server.internet_text_search({'query':query,'provider':'searchapi','top_k':6,'face_features':features})
assert not data.get('error'),data.get('error')
assert data.get('face_filter',{}).get('applied') is True
for row in data['results']:
 assert row['thumbnail_url'].startswith('data:image/jpeg;base64,') and row['thumbnail_url']==row['media_url'];v=row['face_verification'];assert v['skin']=='light' and v['matches']['skin'] is True and all(x is not False for x in v['matches'].values())
summary={'provider':data['provider'],'verification':data['face_filter'],'results':len(data['results']),'seconds':round(time.monotonic()-start,1),'selected_traits':features,'checks':[r['face_verification'] for r in data['results']]}
(root/'docs/face-detail-live-2026-11-30.json').write_text(json.dumps(summary,indent=2),encoding='utf8');print('LIVE FACE FILTER',json.dumps({k:summary[k] for k in ['provider','verification','results','seconds']}),flush=True)
