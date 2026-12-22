import sys,base64,json
from pathlib import Path
root=Path.cwd();sys.path.insert(0,str(root/'scripts'));import server
old=json.loads((root/'docs/production-after-v46.json').read_text());results=[]
for item in old:
 raw=(root/'data/open_images/images/validation'/(item['query']+'.jpg')).read_bytes()
 response=server.experimental_local_search({'mode':'image','image':'data:image/jpeg;base64,'+base64.b64encode(raw).decode(),'top_k':6})
 assert response.get('reranker')=='dinov2-small',response.get('reranker')
 assert set(item['ids'])=={r['image_id'] for r in response['results']},item['subject']
 assert all(isinstance(r['visual_descriptor_similarity'],float) for r in response['results'])
 result={'subject':item['subject'],'count':len(response['results']),'same_candidate_set':True,'first_image':response['results'][0]['image_id']};results.append(result);print(result,flush=True)
(root/'docs/production-hybrid-v47.json').write_text(json.dumps(results,indent=2),encoding='utf8')
