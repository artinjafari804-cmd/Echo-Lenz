"""Build a resumable candidate index beside the active CLIP index."""
import sys,json,time,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'models'));import local_dino as dino
folder=root/'data/local-dinov2';rows=[json.loads(l) for l in (root/'data/local-clip/openclip-vit-b32-laion2b/full/images.jsonl').open(encoding='utf8') if l.strip()];ids=[r['image_id'] for r in rows]
identity=hashlib.sha256(('\n'.join(ids)).encode()).hexdigest();state=folder/'build-state.json';vectors=folder/'candidate.npy'
start=0
if state.exists():
 previous=json.loads(state.read_text());assert previous['ids_sha256']==identity;start=previous['next']
matrix=np.lib.format.open_memmap(vectors,mode='r+' if vectors.exists() else 'w+',dtype='float32',shape=(len(ids),384));dino.load();began=time.monotonic()
def prepare(id):return dino.prepare((root/'data/open_images/images/validation'/(id+'.jpg')).read_bytes())
with ThreadPoolExecutor(max_workers=4) as pool:
 for at in range(start,len(ids),16):
  batch=list(pool.map(prepare,ids[at:at+16]));matrix[at:at+len(batch)]=dino.encode_batch(batch)
  matrix.flush();state.write_text(json.dumps({'ids_sha256':identity,'next':at+len(batch)}),encoding='utf8')
  if at%160==0:print('DINO_INDEX',at+len(batch),'/',len(ids),'seconds',round(time.monotonic()-began),flush=True)
(folder/'ids.json').write_text(json.dumps(ids),encoding='utf8');(folder/'candidate-manifest.json').write_text(json.dumps({'model':'facebook/dinov2-small','revision':'ed25f3a31f01632728cabb09d1542f84ab7b0056','dimension':384,'count':len(ids),'normalized':True,'ids_sha256':identity,'weights_sha256':hashlib.sha256((folder/'weights/model.safetensors').read_bytes()).hexdigest()},indent=2),encoding='utf8')
print('DINO_INDEX_COMPLETE',len(ids),flush=True)
