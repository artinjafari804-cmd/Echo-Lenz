"""Snapshot actual production image search before/after corpus activation."""
import sys,json,base64,time
from pathlib import Path
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'scripts'));import server
mode=sys.argv[1];queries=[]
report=json.loads((root/'docs/dataset-retrieval-audit-v46.json').read_text())
for subject in ['Fish','Car','Painting','Food','Dress','Dog','Flower','Computer']:
 item=next((r for r in report['queries'] if r['subject']==subject),None)
 if item:queries.append(item)
rows=[]
for query in queries:
 raw=(root/'data/open_images/images/validation'/(query['query_id']+'.jpg')).read_bytes();start=time.monotonic()
 result=server.experimental_local_search({'mode':'image','image':'data:image/jpeg;base64,'+base64.b64encode(raw).decode(),'top_k':6})
 entries=result['results'];hits=sum(query['subject'].lower() in [l.lower() for l in r.get('labels',[])] for r in entries)
 item={'query':query['query_id'],'subject':query['subject'],'results':len(entries),'category_hits':hits,'seconds':round(time.monotonic()-start,2),'ids':[r['image_id'] for r in entries]};rows.append(item);print(item,flush=True)
(root/f'docs/production-{mode}-v46.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
