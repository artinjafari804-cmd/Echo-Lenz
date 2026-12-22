"""Live provider smoke using public CC-BY dataset references; never logs credentials."""
import sys,json,base64,time,concurrent.futures
from pathlib import Path
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'scripts'));import server
fish=root/'data/open_images/images/validation/284279846a791a0d.jpg'
results={}
def chat():
 data=server.chat({'message':'For a science fair jury, explain in two sentences what Echo Lenz does and one important limitation.'});assert data['answer'].strip() and data['provider']!='local_guide';return {'provider':data['provider'],'answer':data['answer']}
def caption():
 data=server.pollinations_vision.analyze(fish.read_bytes());assert data['category']=='living' and 'fish' in data['captions']['en'].lower();assert data['service_query']=='';assert len(data['captions'])>=7;return data
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
 pending={pool.submit(chat):'chat',pool.submit(caption):'caption'}
 for future in concurrent.futures.as_completed(pending):
  name=pending[future]
  try:results[name]=future.result();print('LIVE',name,'PASS',flush=True)
  except Exception as error:results[name]={'error':type(error).__name__+': '+str(error)[:120]};print('LIVE',name,'FAIL',results[name]['error'],flush=True)
images=['data:image/jpeg;base64,'+base64.b64encode((root/'data/open_images/images/validation'/name).read_bytes()).decode() for name in ['4fddfe2560cf0975.jpg','115ef722923602a8.jpg']]
try:
 data=server.compose_image({'images':images,'prompt':'Place the car on top of the roof of the house. One coherent realistic scene.'});raw=base64.b64decode(data['image'].split(',',1)[1]);(root/'docs/live-compose-v47.png').write_bytes(raw);results['composition']={'provider':data['provider'],'model':data['model'],'bytes':len(raw),'intent':data['intent']};print('LIVE composition PASS',results['composition'],flush=True)
except Exception as error:results['composition']={'error':type(error).__name__+': '+str(error)[:120]};print('LIVE composition FAIL',results['composition'],flush=True)
(root/'docs/live-providers-v47.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
