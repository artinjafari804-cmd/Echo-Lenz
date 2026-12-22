"""Live provider smoke using public CC-BY dataset references; never logs credentials."""
import sys,json,base64,time,concurrent.futures
from pathlib import Path
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'scripts'));import server
fish=root/'data/open_images/images/validation/284279846a791a0d.jpg'
results=json.loads((root/'docs/live-providers-v47.json').read_text(encoding='utf8'))
images=['data:image/jpeg;base64,'+base64.b64encode((root/'data/open_images/images/validation'/name).read_bytes()).decode() for name in ['4fddfe2560cf0975.jpg','115ef722923602a8.jpg']]
try:
 data=server.compose_image({'images':images,'prompt':'Place the car on top of the roof of the house. One coherent realistic scene.'});raw=base64.b64decode(data['image'].split(',',1)[1]);(root/'docs/live-compose-v47.png').write_bytes(raw);results['composition']={'provider':data['provider'],'model':data['model'],'bytes':len(raw),'intent':data['intent']};print('LIVE composition PASS',results['composition'],flush=True)
except Exception as error:results['composition']={'error':type(error).__name__+': '+str(error)[:120]};print('LIVE composition FAIL',results['composition'],flush=True)
(root/'docs/live-providers-v47.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
