"""Build persistent face presets using the site's explicitly supplied fal key.
Dry-run by default; --generate makes paid model requests. Interrupted jobs resume.
"""
import argparse,base64,hashlib,io,json,os,re,sys,time
from pathlib import Path
from urllib.parse import urlsplit
import requests
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'models'))
import face_traits
ENDPOINT='google/nano-banana-2.1/edit'
OPTIONS={**face_traits.OPTIONS,**face_traits.DETAIL_OPTIONS}
BASE={'face':'oval','skin':'#f3c4a4','eyes':'almond','brows':'soft','nose':'small','mouth':'soft','hair':'long','hairColor':'#211b29','eyeColor':'brown','hairTexture':'straight','expression':'neutral'}
OUT=ROOT/'site/assets/face-presets'
JOURNAL=ROOT/'tmp/face-preset-jobs'
def write(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)
def tasks():
 for gender in ['woman','man']:
  base={**BASE,'gender':gender,'hair':'long' if gender=='woman' else 'short'}
  # The first distinctive hairstyle is also the initial end-to-end generation test.
  for trait in ['hair','face','skin','eyes','brows','nose','mouth','hairColor','eyeColor','hairTexture','expression']:
   for value in sorted(OPTIONS[trait]-{'any'},key=lambda v:(v!='curly',v)):
    features={**base,trait:value}
    if trait=='hair' and value=='curly':features['hairTexture']='curly'
    if trait=='mouth' and value=='smile':features['expression']='gentle smile'
    if trait=='expression' and value=='neutral':features['mouth']='soft'
    token=hashlib.sha256(json.dumps(features,sort_keys=True).encode()).hexdigest()[:16]
    yield {'id':token,'gender':gender,'trait':trait,'value':value,'features':features,'url':'/assets/face-presets/'+token+'.jpg'}
def prompt(task):
 return ('Edit this adult studio photograph for a face-builder preset. Keep the SAME adult person, '
 'same head position, gaze, exact facial feature placement, black shirt, camera framing, background and neutral lighting. '
 'Keep the full head and hair inside the square photograph; retain photographic pores and fine hair strands. '
 'Apply the following selected visible traits, with special priority to '+task['trait']+' = '+task['value']+'. '
 'The selected trait must be clearly visible. No text, collage, borders, extra people, drawing, cartoon or comparison panels. '
 +face_traits.trait_descriptions(task['features']))
def queue_url(url):
 p=urlsplit(url)
 if p.scheme!='https' or p.hostname!='queue.fal.run' or p.port is not None:raise ValueError('invalid_queue_url')
 return url
def generate(task,session,key):
 journal=JOURNAL/(task['id']+'.json')
 if journal.exists():
  job=json.loads(journal.read_text(encoding='utf-8'))
  if job.get('submission_uncertain'):raise RuntimeError('submission_uncertain_check_fal_history_before_retry')
 else:
  raw=(ROOT/'site/assets'/('portrait-'+task['gender']+'-hd.jpg')).read_bytes()
  body={'prompt':prompt(task),'image_urls':['data:image/jpeg;base64,'+base64.b64encode(raw).decode()],'num_images':1,'aspect_ratio':'1:1','resolution':'1K','output_format':'jpeg'}
  write(journal,{'submission_uncertain':True,'endpoint':ENDPOINT,'preset_id':task['id']})
  try:
   r=session.post('https://queue.fal.run/'+ENDPOINT,headers={'Authorization':'Key '+key},json=body,timeout=(8,30))
  except requests.ConnectTimeout:
   journal.unlink()  # A connection was never established; no job was submitted.
   raise
  if not r.ok:
   # Never dump raw provider headers or credentials.
   try:d=r.json()
   except ValueError:d={}
   error={'status':r.status_code,'detail':str(d.get('detail',d.get('message','')))[:300].replace(key,'[redacted]')}
   write(ROOT/'docs/face-preset-provider-error.json',error)
   journal.unlink()  # Explicit rejection: the request was not accepted as a queue job.
   raise RuntimeError('fal_submit_http_'+str(r.status_code))
  job=r.json();job.update(endpoint=ENDPOINT,preset_id=task['id']);write(journal,job)
 for field in ['status_url','response_url']:queue_url(job[field])
 deadline=time.monotonic()+180
 while time.monotonic()<deadline:
  r=session.get(job['status_url'],headers={'Authorization':'Key '+key},timeout=(8,15));r.raise_for_status();state=r.json()
  if state.get('status')=='COMPLETED':break
  time.sleep(2)
 else:raise RuntimeError('fal_job_pending_resume_later')
 r=session.get(job['response_url'],headers={'Authorization':'Key '+key},timeout=(8,20));r.raise_for_status();result=r.json()
 url=result['images'][0]['url'];p=urlsplit(url)
 if p.scheme!='https' or not (p.hostname=='fal.media' or p.hostname.endswith('.fal.media')):raise ValueError('invalid_output_host')
 r=session.get(url,timeout=(8,35));r.raise_for_status();raw=r.content
 if len(raw)>15*1024*1024:raise ValueError('image_too_large')
 with Image.open(io.BytesIO(raw)) as im:
  im.verify()
  if im.format!='JPEG':raise ValueError('unexpected_image_format')
 target=OUT/(task['id']+'.jpg');target.write_bytes(raw)
 job.update(output=task['url'],completed=True);write(journal,job)
 return task

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--generate',action='store_true');parser.add_argument('--limit',type=int);args=parser.parse_args()
 planned=list({task['id']:task for task in tasks()}.values());print('Planned presets:',len(planned),flush=True)
 if not args.generate:return
 from dotenv import dotenv_values
 key=dotenv_values(ROOT/'.env').get('FAL_KEY','').strip()
 if not key:raise RuntimeError('fal_key_missing')
 OUT.mkdir(parents=True,exist_ok=True)
 session=requests.Session();session.trust_env=False
 manifest=OUT/'manifest.json'
 current=json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {'version':1,'model':ENDPOINT,'presets':[]}
 saved={p['id']:p for p in current['presets']}
 done=0
 for task in planned:
  if task['id'] in saved and (OUT/(task['id']+'.jpg')).exists():continue
  try:generate(task,session,key)
  except Exception as e:
   print('Stopped:',type(e).__name__,str(e).replace(key,'[redacted]')[:120],flush=True);return 1
  saved[task['id']]=task;current['presets']=list(saved.values());current.update(planned=len(planned),complete=len(saved)==len(planned));write(manifest,current)
  done+=1;print('Saved',len(saved),'/',len(planned),task['gender'],task['trait'],task['value'],flush=True)
  if args.limit and done>=args.limit:break
 return 0
if __name__=='__main__':raise SystemExit(main())
