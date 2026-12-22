import sys,json
from pathlib import Path
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'scripts'));import server
from models import nearby_places
result=nearby_places.nearby({'query':'restaurants','latitude':51.508,'longitude':-.1281,'language':'en'},server.model.api1)
assert result['places'] and result['search_area']=='automatic'
distances=[p['distance_m'] for p in result['places']]
assert distances==sorted(distances) and len(distances)<=6
assert len({(p['name'].casefold(),round(p['latitude'],5),round(p['longitude'],5)) for p in result['places']})==len(distances)
(root/'docs/locations-live-v52.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print('PASS live SearchAPI Maps: automatic area,',len(distances),'distinct places, distances:',distances,flush=True)
