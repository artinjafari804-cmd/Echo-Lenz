import sys,base64,time,json
from pathlib import Path
from unittest.mock import patch
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'scripts'));import server
raw=(root/'data/open_images/images/validation/284279846a791a0d.jpg').read_bytes();start=time.monotonic()
# Only the failed upload is injected; vision and image search use real configured APIs.
with patch.object(server.model,'upload_image',side_effect=RuntimeError('upload_failed')):
 data=server.search({'image':'data:image/jpeg;base64,'+base64.b64encode(raw).decode(),'mode':'full','provider':'searchapi','consent':True})
assert data['search_method']=='related_topic' and len(data['results'])>=6
summary={'passed':True,'simulated_component':'upload service unavailable','actual_services':['Pollinations vision','SearchAPI Google Images'],'count':len(data['results'][:6]),'method':data['search_method'],'provider':data['provider'],'seconds':round(time.monotonic()-start,1)}
(root/'docs/search-recovery-live-v54.json').write_text(json.dumps(summary,indent=2),encoding='utf8');print(json.dumps(summary),flush=True)
