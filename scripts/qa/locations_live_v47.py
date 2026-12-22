import sys,json
from pathlib import Path
root=Path.cwd();sys.path.insert(0,str(root/'scripts'));import server
from models.nearby_places import nearby,route
places=nearby({'query':'restaurants','latitude':51.508,'longitude':-.1281,'radius_m':1000,'language':'en'},server.model.api1)
assert places['places'] and all(p['distance_m']<=1000 for p in places['places']);assert len({p['place_id'] or p['name'] for p in places['places']})==len(places['places']);assert [p['distance_m'] for p in places['places']]==sorted(p['distance_m'] for p in places['places'])
(root/'docs/places-london-live-v47.json').write_text(json.dumps(places,ensure_ascii=False,indent=2),encoding='utf8')
print('REAL_PLACES',[(p['name'],p['distance_m']) for p in places['places']],flush=True)
p=places['places'][-1];r=route({'latitude':51.508,'longitude':-.1281,'destination_latitude':p['latitude'],'destination_longitude':p['longitude'],'place_id':p['place_id'],'travel_mode':'walking','language':'en'},server.model.api1)
assert r['distance_m']>=0 and r['duration_s']>=0;print('REAL_ROUTE',r,flush=True)
(root/'docs/locations-live-v47.json').write_text(json.dumps({'places':places,'route':r},ensure_ascii=False,indent=2),encoding='utf8')
