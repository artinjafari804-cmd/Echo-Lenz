import requests,json,base64,time
from pathlib import Path
root=Path(__file__).resolve().parents[2];session=requests.Session();session.trust_env=False;base='http://127.0.0.1:8767'
health=session.get(base+'/health',timeout=15).json();assert health['build'].endswith('v48') and health['openclip_indexed']==10000;print('LIVE_BUILD',health['build'],'DATASET',health['openclip_indexed'],flush=True)
raw=(root/'data/open_images/images/validation/284279846a791a0d.jpg').read_bytes();start=time.monotonic()
r=session.post(base+'/experimental/local-search',json={'mode':'image','image':'data:image/jpeg;base64,'+base64.b64encode(raw).decode(),'top_k':6},timeout=240);r.raise_for_status();data=r.json();assert len(data['results'])==6;assert data.get('reranker')=='dinov2-small'
for row in data['results']:
 photo=session.get(base+'/dataset-image/'+row['image_id'],timeout=10);assert photo.status_code==200 and photo.content[:2]==b'\xff\xd8'
print('LIVE_IMAGE_RESULTS',len(data['results']),'seconds',round(time.monotonic()-start,2),flush=True)
r=session.post(base+'/experimental/local-search',json={'mode':'text','query':'a fish swimming underwater','top_k':6},timeout=60);r.raise_for_status();text=r.json();assert len(text['results'])>0
print('LIVE_TEXT_RESULTS',len(text['results']),flush=True)
(root/'docs/live-local-v48.json').write_text(json.dumps({'health':{'build':health['build'],'indexed':health['openclip_indexed']},'image_results':len(data['results']),'image_ids':[r['image_id'] for r in data['results']],'text_results':len(text['results'])},indent=2),encoding='utf8')
