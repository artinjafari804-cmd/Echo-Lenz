"""Submission audit: real configured services and actual local indexes, no UI fixtures."""
import sys,json,base64,time,concurrent.futures
from pathlib import Path
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'scripts'));import server
out=root/'docs/submission-audit';out.mkdir(parents=True,exist_ok=True)
fish=(root/'data/open_images/images/validation/284279846a791a0d.jpg').read_bytes()
dataurl=lambda raw:'data:image/jpeg;base64,'+base64.b64encode(raw).decode()
features={'gender':'woman','face':'oval','skin':'#f3c4a4','eyes':'almond','brows':'soft','nose':'small','mouth':'soft','hair':'long','hairColor':'#5b342b'}
def chat():
 r=server.chat({'message':'Explain Echo Lenz in one sentence.'});assert r['answer'].strip() and r['provider']!='local_guide';return {'provider':r['provider']}
def captions():
 r=server.pollinations_vision.analyze(fish);assert r['category']=='living' and len(r['captions'])>=7;return {'provider':r['provider'],'category':r['category'],'languages':list(r['captions'])}
def local():
 image=server.experimental_local_search({'mode':'image','image':dataurl(fish),'top_k':6});assert len(image['results'])==6
 text=server.experimental_local_search({'mode':'text','query':'a fish swimming underwater','top_k':6});assert text['results']
 region=server.experimental_local_search({'mode':'region','image':dataurl(fish),'top_k':6});assert region['results']
 targets=[{'key':'same','source':'internal','image_id':'284279846a791a0d'}]
 metrics=server.experimental_visual_similarity({'mode':'image','image':dataurl(fish),'targets':targets,'segmentation_provider':'local'})
 assert metrics['results'] and isinstance(metrics['results'][0].get('color'),(int,float))
 return {'image':len(image['results']),'text':len(text['results']),'region':len(region['results']),'reranker':image.get('reranker'),'measurements':metrics['results']}
def online():
 r=server.search({'image':dataurl(fish),'mode':'full','provider':'searchapi','consent':True});assert len(r['results'])>=6;return {'provider':r['provider'],'method':r['search_method'],'count':6}
def random():
 a=server.random_photo();b=server.random_photo();assert a['image']!=b['image'];return {'distinct':True}
def composition():
 photos=[dataurl((root/'data/open_images/images/validation'/name).read_bytes()) for name in ['4fddfe2560cf0975.jpg','115ef722923602a8.jpg']]
 r=server.compose_image({'images':photos,'prompt':'Place the car on the roof of the house. Make a single realistic scene.'});raw=base64.b64decode(r['image'].split(',',1)[1]);(out/'composition.png').write_bytes(raw);return {'provider':r['provider'],'model':r['model'],'bytes':len(raw)}
def face():
 r=server.face_portrait({'features':features});raw=base64.b64decode(r['image'].split(',',1)[1]);(out/'portrait.png').write_bytes(raw);return {'provider':r['provider'],'model':r['model'],'bytes':len(raw)}
def locations():
 r=server.nearby_places.nearby({'query':'restaurants','latitude':51.508,'longitude':-.1281},server.model.api1);assert r['places'];p=r['places'][0]
 route=server.nearby_places.route({'latitude':51.508,'longitude':-.1281,'destination_latitude':p['latitude'],'destination_longitude':p['longitude'],'place_id':p['place_id']},server.model.api1)
 return {'places':len(r['places']),'route_m':route['distance_m']}
results={}
jobs={'chat':chat,'captions':captions,'local_and_measurements':local,'online_search':online,'random':random,'locations':locations,'composition':composition,'face_generation':face}
def run(name,fn):
 start=time.monotonic()
 try:return name,{'passed':True,'seconds':round(time.monotonic()-start,1),'result':fn()}
 except Exception as e:
  message=str(e) if isinstance(e,ValueError) and str(e).startswith(('pollinations_','face_')) else type(e).__name__
  return name,{'passed':False,'error':message,'seconds':round(time.monotonic()-start,1)}
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
 futures=[pool.submit(run,name,fn) for name,fn in jobs.items()]
 for f in concurrent.futures.as_completed(futures):
  name,result=f.result();results[name]=result;(out/'results.json').write_text(json.dumps(results,indent=2),encoding='utf8');print(name,json.dumps(result),flush=True)
print('AUDIT FINISHED',all(r['passed'] for r in results.values()),flush=True)
