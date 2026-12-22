from pathlib import Path
import sys,base64,json,time
root=Path.cwd();sys.path.insert(0,str(root/'scripts'));import server
photo=root/'data/open_images/images/validation/284279846a791a0d.jpg'
start=time.monotonic()
result=server.search({'image':'data:image/jpeg;base64,'+base64.b64encode(photo.read_bytes()).decode(),'mode':'full','provider':'searchapi','consent':True})
rows=result['results'][:6]
print('REAL_WEB_SEARCH',result['provider'],'results',len(rows),'seconds',round(time.monotonic()-start),flush=True)
assert len(rows)==6
(root/'docs/fish-web-search-v42.json').write_text(json.dumps({'provider':result['provider'],'results':[{'title':r['title'],'source':r['source_name']} for r in rows]},ensure_ascii=False,indent=2),encoding='utf-8')
