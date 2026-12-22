"""Restore only missing indexed originals from official CVDF; stage until quality audit."""
import hashlib,json,threading,io,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import requests
from PIL import Image
root=Path(__file__).resolve().parents[1];full=root/'data/local-clip/openclip-vit-b32-laion2b/full';images=root/'data/open_images/images/validation';stage=root/'data/local-clip/restored-candidate';stage.mkdir(exist_ok=True)
rows=[json.loads(l) for l in (full/'images.jsonl').open(encoding='utf8') if l.strip()]
checks={r['image_id']:r for l in (root/'data/open_images/metadata/validation/download_state.jsonl').open(encoding='utf8') if (r:=json.loads(l)).get('status')=='valid'}
before=[r['image_id'] for r in rows if (images/(r['image_id']+'.jpg')).is_file()]
(root/'docs/dataset-before-v46.json').write_text(json.dumps({'available':before,'total':len(rows)}),encoding='utf8')
missing=[r['image_id'] for r in rows if r['image_id'] not in set(before)]
(root/'docs/dataset-missing-v46.json').write_text(json.dumps(missing),encoding='utf8')
local=threading.local()
def download(id):
 expected=checks.get(id,{}).get('sha256')
 if not expected:return {'id':id,'error':'no_recorded_checksum'}
 path=stage/(id+'.jpg')
 if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()==expected:return {'id':id,'bytes':path.stat().st_size,'verified':True}
 if not hasattr(local,'session'):local.session=requests.Session()
 for attempt in range(3):
  try:
   response=local.session.get('https://open-images-dataset.s3.amazonaws.com/validation/'+id+'.jpg',timeout=(10,25),stream=True);response.raise_for_status();body=bytearray()
   for chunk in response.iter_content(65536):
    body.extend(chunk)
    if len(body)>8000000:raise ValueError('image_size_limit')
   if hashlib.sha256(body).hexdigest()!=expected:raise ValueError('checksum_mismatch')
   with Image.open(io.BytesIO(body)) as image:image.verify()
   temporary=path.with_suffix('.part');temporary.write_bytes(body);temporary.replace(path)
   return {'id':id,'bytes':len(body),'verified':True}
  except (requests.RequestException,ValueError,OSError) as error:reason=type(error).__name__+':'+str(error)[:80]
 return {'id':id,'error':reason}
print('BEFORE',len(before),'MISSING',len(missing),flush=True);results=[];started=time.monotonic()
with ThreadPoolExecutor(max_workers=8) as pool:
 for future in as_completed([pool.submit(download,id) for id in missing]):
  results.append(future.result())
  if len(results)%100==0:print('STAGED',len(results),'OK',sum(r.get('verified',False) for r in results),'seconds',round(time.monotonic()-started),flush=True)
report={'source':'https://github.com/cvdfoundation/open-images-dataset','before':len(before),'missing':len(missing),'verified':sum(r.get('verified',False) for r in results),'bytes':sum(r.get('bytes',0) for r in results),'results':results}
(root/'docs/dataset-download-v46.json').write_text(json.dumps(report,indent=2),encoding='utf8');print('COMPLETE',report['verified'],report['bytes'],flush=True)
