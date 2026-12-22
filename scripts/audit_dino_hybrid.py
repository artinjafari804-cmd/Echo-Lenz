"""Select fusion on a development set; gate deployment on disjoint held-out queries."""
import json,hashlib,time
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1];full=root/'data/local-clip/openclip-vit-b32-laion2b/full';droot=root/'data/local-dinov2'
assert (droot/'candidate-manifest.json').exists(),'DINO index incomplete'
rows=[json.loads(l) for l in (full/'images.jsonl').open(encoding='utf8') if l.strip()];ids=[r['image_id'] for r in rows];lookup={id:i for i,id in enumerate(ids)}
assert ids==json.loads((droot/'ids.json').read_text())
clip=np.load(full/'vectors.npy');dino=np.load(droot/'candidate.npy');assert np.isfinite(dino).all() and np.max(np.abs(np.linalg.norm(dino,axis=1)-1))<.001
labels=[{v['name'] for v in r.get('positive_labels',[])} for r in rows]
old=json.loads((root/'docs/dataset-retrieval-audit-v46.json').read_text());dev=[(lookup[r['query_id']],r['subject']) for r in old['queries']];used={i for i,s in dev};hold=[]
for subject in sorted({s for i,s in dev}):
 candidates=[i for i in range(len(rows)) if i not in used and subject in labels[i]]
 candidates.sort(key=lambda i:hashlib.sha256(('echo-lenz-heldout-v47:'+ids[i]).encode()).hexdigest())
 for i in candidates[:4]:hold.append((i,subject));used.add(i)
methods=[{'type':'baseline','alpha':1.0}]+[{'type':kind,'alpha':alpha} for kind in ['cosine','rrf'] for alpha in [0,.25,.5,.75]]
def evaluate(queries,configs):
 c=clip[[i for i,s in queries]]@clip.T;d=dino[[i for i,s in queries]]@dino.T;reports={json.dumps(config,sort_keys=True):[] for config in configs}
 for n,(i,subject) in enumerate(queries):
  # Identical and near-duplicate reference photos are removed for every method.
  excluded=c[n]>.98;excluded[i]=True
  for config in configs:
   alpha=config['alpha'];key=json.dumps(config,sort_keys=True)
   candidates=np.argsort(-np.where(~excluded,c[n],-np.inf))[:6]
   if config['type']=='baseline':ordered=list(candidates)
   elif config['type']=='cosine':ordered=list(candidates[np.argsort(-(alpha*c[n,candidates]+(1-alpha)*d[n,candidates]))])
   else:
    cr=np.arange(1,7);dr=np.empty(6);dr[np.argsort(-d[n,candidates])]=np.arange(1,7)
    score=alpha/(60+cr)+(1-alpha)/(60+dr);ordered=list(candidates[np.argsort(-score)])
   correct=sum(subject in labels[j] for j in ordered)
   relevance=np.array([subject in labels[j] for j in ordered],dtype=float);discount=1/np.log2(np.arange(2,8));ideal=np.sort(relevance)[::-1]@discount;ndcg=float(relevance@discount/ideal) if ideal else 0.0
   reports[key].append({'precision_at_1':float(relevance[0]),'ndcg_at_6':ndcg,'query_id':ids[i],'subject':subject,'precision_at_6':correct/6,'hit_at_6':int(correct>0),'returned':len(ordered),'ids':[ids[j] for j in ordered]})
 return {key:{'precision_at_1':float(np.mean([x['precision_at_1'] for x in values])),'ndcg_at_6':float(np.mean([x['ndcg_at_6'] for x in values])),'precision_at_6':float(np.mean([x['precision_at_6'] for x in values])),'hit_at_6':float(np.mean([x['hit_at_6'] for x in values])),'mean_returned':float(np.mean([x['returned'] for x in values])),'queries':values} for key,values in reports.items()}
print('HYBRID_DEV',len(dev),'HELDOUT',len(hold),flush=True)
development=evaluate(dev,methods);baseline_key=json.dumps(methods[0],sort_keys=True);base=development[baseline_key]
for key,value in development.items():print('DEV',key,round(value['precision_at_6'],4),round(value['hit_at_6'],4),flush=True)
allowed=[key for key in development if key!=baseline_key and development[key]['precision_at_1']>=base['precision_at_1']]
if not allowed:
 (root/'docs/hybrid-development-rejected-v47.json').write_text(json.dumps(development,indent=2),encoding='utf8')
 raise RuntimeError('No fusion preserved development hit rate')
chosen=max(allowed,key=lambda key:development[key]['ndcg_at_6']);config=json.loads(chosen)
held=evaluate(hold,[methods[0],config]);new=held[chosen];old=held[baseline_key]
passes=new['ndcg_at_6']>=old['ndcg_at_6']+.01 and new['precision_at_1']>=old['precision_at_1'] and new['hit_at_6']>=old['hit_at_6']
result={'selected':config,'candidate_policy':'preserve_existing_six','development':development,'heldout':held,'gate_passed':passes,'method_note':'Disjoint deterministic query sets, identical reference and CLIP near-duplicates excluded, human-verified category agreement. Not a probability or identity score.'}
(root/'docs/hybrid-audit-v47.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print('HELDOUT_BEFORE',old['precision_at_1'],old['ndcg_at_6'],'AFTER',new['precision_at_1'],new['ndcg_at_6'],'GATE',passes,flush=True)
if passes:
 (droot/'approved-fusion.json').write_text(json.dumps({'config':dict(config,mode='rerank_only'),'candidate_policy':'preserve_existing_six','heldout_before':{k:v for k,v in old.items() if k!='queries'},'heldout_after':{k:v for k,v in new.items() if k!='queries'},'index':json.loads((droot/'candidate-manifest.json').read_text())},indent=2),encoding='utf8')
