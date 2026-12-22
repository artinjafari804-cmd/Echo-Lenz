"""Leave-one-image-out category retrieval audit with frozen CLIP vectors.
This is a verified-label retrieval proxy, not a human perceptual accuracy score.
"""
import json,time
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1];full=root/'data/local-clip/openclip-vit-b32-laion2b/full'
rows=[json.loads(l) for l in (full/'images.jsonl').open(encoding='utf8') if l.strip()];vectors=np.load(full/'vectors.npy',mmap_mode='r')
before=set(json.loads((root/'docs/dataset-before-v46.json').read_text())['available']);stage=root/'data/local-clip/restored-candidate';images=root/'data/open_images/images/validation'
after={r['image_id'] for r in rows if (images/(r['image_id']+'.jpg')).is_file() or (stage/(r['image_id']+'.jpg')).is_file()}
subjects=['Fish','Dog','Cat','Bird','Butterfly','Insect','Horse','Elephant','Monkey','Rabbit','Reptile','Car','Truck','Bus','Motorcycle','Bicycle','Airplane','Boat','Train','Ship','Building','House','Flower','Tree','Plant','Mountain','Food','Pizza','Cake','Fruit','Vegetable','Bread','Drink','Dress','Shirt','Footwear','Shoe','Hat','Bag','Handbag','Watch','Clock','Camera','Computer','Laptop','Mobile phone','Chair','Table','Couch','Bed','Bottle','Cup','Bowl','Plate','Guitar','Piano','Ball','Book','Painting','Sculpture']
labels=[{x['name'] for x in r.get('positive_labels',[])} for r in rows]
selected=[];used=set()
for subject in subjects:
 eligible=[i for i,r in enumerate(rows) if r['image_id'] in before and subject in labels[i]]
 # Stable ID order, up to four queries from each predeclared category.
 for i in sorted(eligible,key=lambda i:rows[i]['image_id'])[:4]:
  if i not in used:selected.append((i,subject));used.add(i)
print('AUDIT_QUERIES',len(selected),'CATEGORIES',len(set(s for i,s in selected)),flush=True)
mask_before=np.array([r['image_id'] in before for r in rows]);mask_after=np.array([r['image_id'] in after for r in rows]);querymatrix=np.array(vectors[[i for i,s in selected]])
scores=querymatrix@vectors.T
measurements=[]
for n,(i,subject) in enumerate(selected):
 score=scores[n].copy();score[i]=-np.inf
 # Suppress near-duplicates; no query-as-result shortcut.
 score[score>.98]=-np.inf
 def measure(mask):
  values=np.where(mask,score,-np.inf);top=np.argsort(values)[-6:][::-1];correct=[subject in labels[j] for j in top]
  return {'precision_at_6':sum(correct)/6,'hit_at_6':int(any(correct)),'hits_above_060':int(sum(c and values[j]>.60 for c,j in zip(correct,top))),'ids':[rows[j]['image_id'] for j in top]}
 measurements.append({'query_id':rows[i]['image_id'],'subject':subject,'before':measure(mask_before),'after':measure(mask_after)})
summary={}
for mode in ['before','after']:
 summary[mode]={key:round(float(np.mean([m[mode][key] for m in measurements])),5) for key in ['precision_at_6','hit_at_6','hits_above_060']}
summary.update({'queries':len(selected),'categories':len(set(s for i,s in selected)),'before_images':len(before),'after_images':len(after),'method':'Frozen OpenCLIP cosine neighbors; own image and near-duplicates >.98 excluded; human-verified category labels; no parameter tuning.'})
summary['passes_gate']=summary['after']['precision_at_6']>=summary['before']['precision_at_6'] and summary['after']['hit_at_6']>=summary['before']['hit_at_6'] and len(after)>len(before)
(root/'docs/dataset-retrieval-audit-v46.json').write_text(json.dumps({'summary':summary,'queries':measurements},indent=2),encoding='utf8');print(json.dumps(summary,indent=2),flush=True)
