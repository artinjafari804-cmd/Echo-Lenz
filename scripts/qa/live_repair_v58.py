"""Live local API checks; stores generated images and redacted result metadata."""
import base64,json,sys,time
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parents[2]
kind=sys.argv[1]
s=requests.Session();s.trust_env=False
encode=lambda name:'data:image/jpeg;base64,'+base64.b64encode((ROOT/'site/assets'/name).read_bytes()).decode()
if kind=='chat':
 endpoint='chat';payload={'message':'In one sentence, what can Echo Lenz do?'}
elif kind=='face':
 endpoint='face-portrait';payload={'features':{'gender':'woman','face':'oval','skin':'#f3c4a4','eyes':'almond','brows':'soft','nose':'small','mouth':'soft','hair':'curly','hairColor':'#5b342b','eyeColor':'green','hairTexture':'curly','expression':'gentle smile'}}
else:
 from PIL import Image,ImageDraw
 from io import BytesIO
 refs=[]
 for color,shape in [('red','box'),('blue','ball')]:
  im=Image.new('RGB',(256,256),'white');draw=ImageDraw.Draw(im)
  if shape=='box':draw.rectangle((50,50,205,205),fill=color)
  else:draw.ellipse((50,50,205,205),fill=color)
  stream=BytesIO();im.save(stream,'PNG');refs.append('data:image/png;base64,'+base64.b64encode(stream.getvalue()).decode())
 endpoint='compose-image';payload={'images':refs,'prompt':'Create one scene with the red box from the first image next to the blue ball from the second image on a white tabletop.'}

start=time.monotonic()
try:
 r=s.post('http://127.0.0.1:8767/'+endpoint,json=payload,timeout=(5,190));d=r.json()
 result={'feature':kind,'status':r.status_code,'seconds':round(time.monotonic()-start,1),'provider':d.get('provider'),'model':d.get('model'),'error':d.get('detail',{}).get('error')}
 if d.get('image'):
  raw=base64.b64decode(d['image'].split(',',1)[1]);target=ROOT/'tmp'/('live-v58-'+kind+'.png');target.write_bytes(raw);result.update(image_bytes=len(raw),output=str(target))
 if kind=='chat':result.update(answer=d.get('answer'),remote=d.get('provider')!='local_guide')
except Exception as e:result={'feature':kind,'error':type(e).__name__,'seconds':round(time.monotonic()-start,1)}
(ROOT/'docs'/('live-v58-'+kind+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=True))
