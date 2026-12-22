"""Activate only byte-verified additions that passed the frozen retrieval audit."""
from pathlib import Path
import hashlib,json,re
root=Path(__file__).resolve().parents[1];stage=(root/'data/local-clip/restored-candidate').resolve();images=(root/'data/open_images/images/validation').resolve()
audit=json.loads((root/'docs/dataset-retrieval-audit-v46.json').read_text())['summary'];download=json.loads((root/'docs/dataset-download-v46.json').read_text());before=json.loads((root/'docs/dataset-before-v46.json').read_text())
assert audit['passes_gate'],'Retrieval gate failed; original dataset remains active'
expected={r['image_id']:r['sha256'] for l in (root/'data/open_images/metadata/validation/download_state.jsonl').open(encoding='utf8') if (r:=json.loads(l)).get('status')=='valid'}
ids=[r['id'] for r in download['results'] if r.get('verified')]
assert len(ids)==audit['after_images']-audit['before_images'], 'Audit does not cover this exact candidate set'
for id in ids:
 assert re.fullmatch('[0-9a-f]{16}',id)
 source=(stage/(id+'.jpg')).resolve();target=(images/(id+'.jpg')).resolve()
 assert source.parent==stage and target.parent==images and root.resolve() in source.parents and root.resolve() in target.parents
 assert source.is_file() and not target.exists()
 assert hashlib.sha256(source.read_bytes()).hexdigest()==expected[id]
for id in ids:(stage/(id+'.jpg')).replace(images/(id+'.jpg'))
(root/'docs/dataset-activation-v46.json').write_text(json.dumps({'source':download['source'],'added':ids,'before':len(before['available']),'after':len(before['available'])+len(ids),'bytes':download['bytes'],'quality_gate':audit},indent=2),encoding='utf8')
print('ACTIVATED',len(ids),'TOTAL',len(before['available'])+len(ids),flush=True)
p=root/'README.md';s=p.read_text(encoding='utf8');s=s.replace('The original OpenCLIP index contains 10,000 entries, so search\nfilters out the 2,250 entries whose image files were not supplied.',f'The local collection now includes {len(before["available"])+len(ids):,} byte-verified images. Missing indexed photos were restored from the official CVDF mirror; the original CLIP checkpoint and embedding vectors were preserved. The before/after category retrieval audit is in docs/dataset-retrieval-audit-v46.json.');p.write_text(s,encoding='utf8')
