import requests,json,hashlib
from pathlib import Path
base='https://huggingface.co/facebook/dinov2-small/resolve/ed25f3a31f01632728cabb09d1542f84ab7b0056/'
folder=Path('data/local-dinov2/weights');folder.mkdir(parents=True,exist_ok=True)
for name in ['config.json','preprocessor_config.json','README.md','model.safetensors']:
 r=requests.get(base+name,timeout=(12,60),stream=True);r.raise_for_status();p=folder/(name+'.part');size=0;digest=hashlib.sha256()
 with p.open('wb') as f:
  for chunk in r.iter_content(65536):
   size+=len(chunk)
   if size>120000000:raise RuntimeError('weight size limit')
   f.write(chunk);digest.update(chunk)
 p.replace(folder/name);print(name,size,digest.hexdigest(),flush=True)
print((folder/'preprocessor_config.json').read_text(),flush=True)
